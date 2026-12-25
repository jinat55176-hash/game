// Re-export all of three, but swap WebGLRenderer for a no-op so the game logic
// (state machine, DOM wiring) can run headlessly under jsdom.
export * from 'three';

export class WebGLRenderer {
  constructor(opts = {}) {
    this.domElement = opts.canvas || document.createElement('canvas');
    this.shadowMap = { enabled: false, type: 0, autoUpdate: true };
    this.capabilities = { isWebGL2: true, maxTextureSize: 4096 };
    this.outputColorSpace = '';
    this.toneMapping = 0;
    this.toneMappingExposure = 1;
    this.info = { render: {}, memory: {} };
    this._px = 1;
  }
  setPixelRatio(v) { this._px = v; }
  getPixelRatio() { return this._px; }
  setSize() {}
  getSize(t) { return t ? t.set(1280, 720) : { width: 1280, height: 720 }; }
  getDrawingBufferSize(t) { return t ? t.set(1280, 720) : { width: 1280, height: 720 }; }
  setRenderTarget() {}
  getRenderTarget() { return null; }
  getClearColor(t) { return t || {}; }
  getClearAlpha() { return 1; }
  setClearColor() {}
  setClearAlpha() {}
  clear() {}
  render() {}
  setViewport() {}
  setScissor() {}
  setScissorTest() {}
  compile() {}
  dispose() {}
  getContext() { return {}; }
}
