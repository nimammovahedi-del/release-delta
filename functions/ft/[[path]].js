// Full-text search data from the R2 bucket (binding PAGES): /ft/<shard>.json, /ft/recs.json, /ft/text/<rif>.json.
// Objects are stored gzipped. Most are passed through as they are; page text and the number shards are
// unpacked first so that Social Security numbers can be masked (same pattern as pipeline/privacy.py).
const SSN = /(?<![\d\-])(?:[\d\u00a2\u00a3\u00a7\u20ac]|\\u00a[237])\d{2} ?(?:[-\u2010-\u2014]|\\u201[0-4]) ?\d{2} ?(?:[-\u2010-\u2014]|\\u201[0-4]) ?\d{4}(?![\d\-])/g;
export const mask = (s) => s.replace(SSN, "XXX-XX-XXXX");

export async function onRequestGet({ request, env, params, waitUntil }) {
  const p = (params.path || []).join("/");
  let key = null;
  if (/^[a-z0-9]{1,2}\.json$|^recs\.json$/.test(p)) key = "ft/" + p;
  else if (/^text\/[\w\-]+\.json$/.test(p)) key = p;
  if (!key) return new Response("Not found", { status: 404 });
  const cache = caches.default;
  const cacheKey = new URL(request.url);
  cacheKey.search = "?masked=1";   // copies cached before masking are never used
  const hit = await cache.match(cacheKey.href);
  if (hit) return hit;
  const obj = await env.PAGES.get(key);
  if (!obj) return new Response("{}", { status: 404, headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=300" } });
  const headers = { "Content-Type": "application/json", "Cache-Control": "public, max-age=3600" };
  let res;
  if (/^text\/|^ft\/\d/.test(key)) {
    const text = await new Response(obj.body.pipeThrough(new DecompressionStream("gzip"))).text();
    res = new Response(mask(text), { headers });
  } else {
    res = new Response(obj.body, { encodeBody: "manual", headers: { ...headers, "Content-Encoding": "gzip", "ETag": obj.httpEtag } });
  }
  waitUntil(cache.put(cacheKey.href, res.clone()));
  return res;
}
