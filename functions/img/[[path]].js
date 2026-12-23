// Serves page images from the R2 bucket (binding PAGES). Cached at the edge for a year.
// Pages that show someone's Social Security number are withheld (list written by pipeline/privacy.py).
import withheld from "../ssn-pages.json";

const NOTE = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 1320" width="1020" height="1320"><rect width="1020" height="1320" fill="#f4f4f2"/><g font-family="system-ui,sans-serif" font-size="30" fill="#444" text-anchor="middle"><text x="510" y="630">This page shows a Social Security number,</text><text x="510" y="674">so its picture is not shown here.</text></g></svg>`;

export function isWithheld(key) {
  const [set, pair, file] = key.split("/");
  const pages = set === "jfk" && withheld[pair.split("__")[0]];
  return !!pages && pages.includes(parseInt(file, 10));
}

export async function onRequestGet({ request, env, params, waitUntil }) {
  const key = (params.path || []).join("/");
  if (!/^[\w.\-]+\/[\w.\-]+\/\d+(-old)?\.webp$/.test(key)) return new Response("Not found", { status: 404 });
  if (isWithheld(key)) return new Response(NOTE, { headers: { "Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=300" } });
  const cache = caches.default;
  const hit = await cache.match(request);
  if (hit) return hit;
  const obj = await env.PAGES.get(key);
  if (!obj) return new Response("Not found", { status: 404, headers: { "Cache-Control": "public, max-age=300" } });
  const res = new Response(obj.body, {
    headers: { "Content-Type": "image/webp", "Cache-Control": "public, max-age=31536000, immutable", "ETag": obj.httpEtag },
  });
  waitUntil(cache.put(request, res.clone()));
  return res;
}
