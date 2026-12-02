const { defineConfig } = require('@vue/cli-service')

// Roda somente com o servidor de desenvolvimento do Vue (npm run serve).
// As chamadas /api sao repassadas ao servidor de desenvolvimento do Flask.
const API_URL = process.env.API_URL || 'http://127.0.0.1:3005'

module.exports = defineConfig({
  publicPath: '/',
  transpileDependencies: [],
  lintOnSave: false,
  devServer: {
    port: 3004,
    proxy: {
      '/api': { target: API_URL, changeOrigin: true }
    }
  },
  chainWebpack: (config) => {
    config.resolve.alias.set('vue$', 'vue/dist/vue.esm-bundler.js')
  }
})
