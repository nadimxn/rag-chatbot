// Runs the embedding model off the main thread, so the page stays responsive.
import { pipeline } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.7.1";

let model;

function load() {
  model ??= pipeline("feature-extraction", "Xenova/multilingual-e5-small", {
    dtype: "q8",
    progress_callback: p => {
      if (p.status === "progress" && p.file.endsWith(".onnx")) {
        postMessage({ progress: `loading model ${Math.round(p.progress)}%` });
      }
    }
  }).catch(err => {
    model = undefined;   // allow another attempt
    throw err;
  });
  return model;
}

onmessage = async ({ data: { id, texts, kind } }) => {
  try {
    const embed = await load();
    const vectors = [];
    for (let i = 0; i < texts.length; i += 8) {
      // E5 models expect every input to start with "query: " or "passage: ".
      const batch = texts.slice(i, i + 8).map(t => `${kind}: ${t}`);
      vectors.push(...(await embed(batch, { pooling: "mean", normalize: true })).tolist());
      if (kind === "passage") {
        postMessage({ progress: `indexing ${Math.round((vectors.length / texts.length) * 100)}%` });
      }
    }
    postMessage({ id, vectors });
  } catch (err) {
    postMessage({ id, error: `The search model could not run: ${err.message}` });
  }
};
