// Full-text search data from the R2 bucket (binding PAGES): /ft/<shard>.json, /ft/recs.json, /ft/text/<rif>.json.
// Objects are stored gzipped; they are passed through as they are.
export async function onRequestGet({ request, env, params, waitUntil }) {
  const p = (params.path || []).join("/");
  let key = null;
  if (/^[a-z0-9]{1,2}\.json$|^recs\.json$/.test(p)) key = "ft/" + p;
  else if (/^text\/[\w\-]+\.json$/.test(p)) key = p;
  if (!key) return new Response("Not found", { status: 404 });
  const cache = caches.default;
  const hit = await cache.match(request);
  if (hit) return hit;
  const obj = await env.PAGES.get(key);
  if (!obj) return new Response("{}", { status: 404, headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=300" } });
  const res = new Response(obj.body, {
    encodeBody: "manual",
    headers: { "Content-Type": "application/json", "Content-Encoding": "gzip", "Cache-Control": "public, max-age=3600", "ETag": obj.httpEtag },
  });
  waitUntil(cache.put(request, res.clone()));
  return res;
}
