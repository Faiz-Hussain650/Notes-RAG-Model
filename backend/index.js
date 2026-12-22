const { randomUUID } = require('crypto');
const express = require('express');
const multer = require('multer');
const cors = require('cors');
const axios = require('axios');
const Redis = require('ioredis');
const { Queue } = require('bullmq');
const { S3Client, PutObjectCommand } = require('@aws-sdk/client-s3');
const scanFile = require('./utils/malware_scanner');

const { REDIS_URL, S3_BUCKET_NAME, AI_SERVICE_URL } = process.env;
const REGION = process.env.S3_REGION || process.env.AWS_REGION;

const MAX_FILE_MB = 10;
const SESSION_TTL = 7200; // seconds

const missing = Object.entries({ REDIS_URL, S3_BUCKET_NAME, AI_SERVICE_URL, S3_REGION: REGION })
    .filter(([, value]) => !value)
    .map(([name]) => name);
if (missing.length) {
    throw new Error(`Missing environment variables: ${missing.join(', ')}`);
}

const redis = new Redis(REDIS_URL, {
    maxRetriesPerRequest: null, // BullMQ insists on this
    retryStrategy: (times) => Math.min(times * 500, 5000),
});
redis.on('connect', () => console.log('Redis connected'));
redis.on('error', (err) => console.error('Redis error:', err.message));

const pdfQueue = new Queue('pdf-processing', {
    connection: redis,
    defaultJobOptions: {
        removeOnComplete: true,
        removeOnFail: { count: 3 },
    },
});

// On AWS the keys are left empty and the SDK uses the ECS task role instead
const { S3_ACCESS_KEY, S3_SECRET_ACCESS_KEY } = process.env;
const s3 = new S3Client({
    region: REGION,
    ...(S3_ACCESS_KEY && {
        credentials: { accessKeyId: S3_ACCESS_KEY, secretAccessKey: S3_SECRET_ACCESS_KEY },
    }),
});

const upload = multer({
    storage: multer.memoryStorage(),
    limits: { fileSize: MAX_FILE_MB * 1024 * 1024, files: 4 },
    fileFilter(req, file, callback) {
        if (file.mimetype !== 'application/pdf') {
            return callback(new Error('Only PDF files are allowed'));
        }
        callback(null, true);
    },
});

const app = express();

app.use(cors({ origin: (process.env.CORS_ORIGINS || '').split(',') }));
app.use(express.json());
app.use((req, res, next) => {
    console.log(`${req.method} ${req.originalUrl}`);
    next();
});

// The load balancer polls this
app.get('/health', (req, res) => {
    res.json({ status: 'healthy' });
});

async function uploadAndQueue(file, { session_id, question, enable_advance_text_detection }) {
    const key = `upload/${session_id}/${randomUUID()}-${file.originalname}`;

    await s3.send(new PutObjectCommand({
        Bucket: S3_BUCKET_NAME,
        Key: key,
        Body: file.buffer,
        ContentType: file.mimetype,
    }));

    await pdfQueue.add('pdf-processing', {
        session_id,
        question,
        enable_advance_text_detection,
        files_data: { filename: file.originalname, s3key: key },
    });
    console.log(`Queued ${key}`);
}

const pdfFields = upload.fields([
    { name: 'notes_pdfs', maxCount: 3 },
    { name: 'syllabus_pdf', maxCount: 1 },
]);

app.post('/express/upload', pdfFields, async (req, res) => {
    const { session_id, question } = req.body;
    const enable_advance_text_detection = req.body.enable_advance_text_detection || 'false';
    const files = [...(req.files?.notes_pdfs || []), ...(req.files?.syllabus_pdf || [])];

    if (!session_id || !question) {
        return res.status(400).json({ error: 'session_id and question are required' });
    }
    if (files.length === 0) {
        return res.status(400).json({ error: 'No PDF files uploaded' });
    }

    try {
        // Off by default because the image doesn't ship with ClamAV
        if (process.env.CLAMAV_ENABLED === 'true') {
            await Promise.all(files.map((file) => scanFile(file.buffer)));
        }

        // The frontend polls /express/result until processed_pdf catches up with uploaded_pdf
        const userKey = `user:${session_id}`;
        await redis
            .multi()
            .del(userKey)
            .hset(userKey, { uploaded_pdf: files.length, processed_pdf: 0 })
            .expire(userKey, SESSION_TTL)
            .exec();

        await Promise.all(
            files.map((file) => uploadAndQueue(file, { session_id, question, enable_advance_text_detection }))
        );

        res.json({ message: 'success', session_id });
    } catch (err) {
        console.error('Upload failed:', err);
        res.status(500).json({ error: 'Could not upload the files, please try again.' });
    }
});

app.get('/express/result/:session_id', async (req, res) => {
    const session = await redis.hgetall(`user:${req.params.session_id}`);

    if (session.error) {
        return res.json({ status: 'failed', error: session.error });
    }

    const done = session.uploaded_pdf && Number(session.processed_pdf) >= Number(session.uploaded_pdf);
    res.json({ status: done ? 'success' : 'pending' });
});

app.post('/api/chat', async (req, res) => {
    const { session_id, question } = req.body || {};

    if (!session_id || !question) {
        return res.status(400).json({ error: 'session_id and question are required' });
    }

    try {
        const { data } = await axios.post(
            `${AI_SERVICE_URL}/api/chat`,
            { session_id, question },
            { timeout: 120000 }
        );
        res.json(data);
    } catch (err) {
        console.error('Chat failed:', err.response?.data || err.message);
        res.status(err.response?.status || 502).json({ error: 'Failed to communicate with AI service' });
    }
});

// Multer errors (too big, not a PDF, too many files) end up here
app.use((err, req, res, next) => {
    console.error(err.message);
    if (err.code === 'LIMIT_FILE_SIZE') {
        return res.status(400).json({ error: `Each PDF has to be under ${MAX_FILE_MB} MB` });
    }
    res.status(400).json({ error: err.message });
});

module.exports = app;
