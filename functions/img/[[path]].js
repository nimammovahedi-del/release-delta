// Serves page images from the R2 bucket (binding PAGES). Cached at the edge for a year.
export async function onRequestGet({ request, env, params, waitUntil }) {
  const key = (params.path || []).join("/");
  if (!/^[\w.\-]+\/[\w.\-]+\/\d+(-old)?\.webp$/.test(key)) return new Response("Not found", { status: 404 });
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
