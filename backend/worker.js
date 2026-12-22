const { Worker } = require('bullmq');
const Redis = require('ioredis');

const { REDIS_URL, AI_SERVICE_URL } = process.env;
const PROCESS_TIMEOUT = 5 * 60 * 1000;

const redis = new Redis(REDIS_URL, { maxRetriesPerRequest: null });
redis.on('connect', () => console.log('Redis connected'));
redis.on('error', (err) => console.error('Redis error:', err.message));

async function processPdf(job) {
    const response = await fetch(`${AI_SERVICE_URL}/api/upload`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_id: job.id, ...job.data }),
        signal: AbortSignal.timeout(PROCESS_TIMEOUT),
    });

    if (!response.ok) {
        throw new Error(`AI service returned ${response.status}: ${await response.text()}`);
    }

    // The AI service answers 200 even when a PDF fails, the reason is in the body
    const result = await response.json();
    if (result.msg !== 'success') {
        throw new Error(result.error || 'Unknown error');
    }
}

const worker = new Worker('pdf-processing', processPdf, {
    connection: redis,
    concurrency: Number(process.env.CONCURRENCY) || 1,
});

worker.on('completed', (job) => {
    console.log(`Job ${job.id} done in ${Date.now() - job.processedOn}ms`);
});

worker.on('failed', async (job, err) => {
    console.error(`Job ${job?.id} failed:`, err.message);
    if (!job) return;

    // Lets the frontend show the error instead of polling until it gives up
    const { session_id, files_data } = job.data;
    await redis
        .hset(`user:${session_id}`, 'error', `Could not process ${files_data.filename}: ${err.message}`)
        .catch((e) => console.error('Could not save the job error:', e.message));
});

worker.on('error', (err) => console.error('Worker error:', err.message));
