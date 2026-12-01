const { defineConfig } = require('@vue/cli-service')

module.exports = defineConfig({
  publicPath: '/corretor/',
  transpileDependencies: [],
  lintOnSave: false,
  devServer: {
    port: 3004,
     allowedHosts: "all"
  },
  chainWebpack: (config) => {
    config.resolve.alias.set('vue$', 'vue/dist/vue.esm-bundler.js')
  }
})
