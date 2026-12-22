const loadEnv = require('./load_env');

async function start() {
    await loadEnv();
    require('./worker');
    console.log('Worker waiting for jobs');
}

start().catch((err) => {
    console.error('Startup failed:', err);
    process.exit(1);
});
