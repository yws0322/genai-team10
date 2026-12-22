const backend=process.env.PM_BACKEND_ORIGIN||'http://127.0.0.1:8742';
export default {distDir:process.env.PM_NEXT_DIST_DIR||'.next',transpilePackages:['animation'],devIndicators:false,experimental:{proxyClientMaxBodySize:'32mb'},
  async rewrites(){return [{source:'/api/:path*',destination:backend+'/api/:path*'}];}};
