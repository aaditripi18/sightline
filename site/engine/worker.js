import { load, scan } from "./sightline.js";

self.onmessage = async ({ data }) => {
  try {
    if (data.load) { await load(); self.postMessage({ ready: true }); return; }
    const result = await scan(new Uint8Array(data.bytes), page => self.postMessage({ page }, [page.image.data.buffer]), data.maxPages);
    self.postMessage({ result });
  } catch (e) {
    self.postMessage({ error: e.message || String(e) });
  }
};
