import axios from 'axios'

// Empty in the Docker build: nginx serves the app and proxies /express and /api
export const express_api = axios.create({
  baseURL: import.meta.env.VITE_EXPRESS_URL,
  timeout: 120_000, // long answers can easily take more than 10 seconds
})
