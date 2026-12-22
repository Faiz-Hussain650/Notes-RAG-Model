// AWS tasks run with MACHINE=gpu and read Infisical, everything else uses .env
async function loadEnv() {
    if (process.env.MACHINE === 'gpu') {
        await require('./load_secrets')();
    } else {
        require('dotenv').config({ quiet: true });
    }
}

module.exports = loadEnv;
