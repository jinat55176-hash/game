// Bundle the headless DOM harness, swapping the bare "three" specifier for a
// shim that stubs WebGLRenderer (postprocessing subpaths stay real).
import * as esbuild from 'esbuild';
import path from 'path';

const shim = path.resolve('test/three-shim.mjs');
await esbuild.build({
  entryPoints: ['test/dom-entry.mjs'],
  bundle: true,
  format: 'esm',
  platform: 'node',
  outfile: 'test/dom-bundle.mjs',
  external: ['jsdom'],
  logLevel: 'error',
  plugins: [{
    name: 'three-shim',
    setup(build) {
      build.onResolve({ filter: /^three$/ }, (args) => {
        if (args.importer && args.importer.includes('three-shim')) return null; // let it resolve normally
        return { path: shim };
      });
    },
  }],
});
console.log('built test/dom-bundle.mjs');
