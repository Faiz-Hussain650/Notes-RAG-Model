// Debug helper: node utils/redis_checker.js
// Prints memory usage and every upload session that is still in Redis.
const path = require('path');
require('dotenv').config({ path: path.resolve(__dirname, '../.env'), quiet: true });
const Redis = require('ioredis');

const redis = new Redis(process.env.REDIS_URL);

async function main() {
    console.log('keys:', await redis.dbsize());
    console.log(await redis.info('memory'));
    console.log(await redis.info('stats'));

    for await (const keys of redis.scanStream({ match: 'user:*', count: 100 })) {
        for (const key of keys) {
            console.log(key, await redis.hgetall(key), `ttl ${await redis.ttl(key)}s`);
        }
    }
}

main()
    .catch((err) => console.error('Redis check failed:', err.message))
    .finally(() => redis.quit());
