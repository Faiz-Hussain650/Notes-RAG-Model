const loadEnv = require('./load_env');

async function start() {
    await loadEnv();

    // index.js reads process.env on import, so it has to come after loadEnv
    const app = require('./index');
    const port = process.env.PORT || 3000;
    app.listen(port, '0.0.0.0', () => console.log(`Express listening on ${port}`));
}

start().catch((err) => {
    console.error('Startup failed:', err);
    process.exit(1);
});
