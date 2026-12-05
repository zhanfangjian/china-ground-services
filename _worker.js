// Cloudflare Pages 前置 Worker：把旧子域 301 到规范主机。
// 背景：项目同时绑定 ground.chinaarrival.xyz（旧）与 chinaground.travel（新），
// Pages 的 _redirects 无法按 Host 分流，因此用最小 Worker 做主机判断；
// 其余请求原样交给静态资源处理器，行为不变。
// 部署顺序要求：先在 CF 后台把 chinaground.travel 绑定为本项目自定义域并确认 DNS 生效，
// 再执行 rest 部署，否则旧域的 301 会指向尚未解析的新域。
const OLD_HOSTS = new Set([
  "ground.chinaarrival.xyz",
  "www.ground.chinaarrival.xyz",
]);
const NEW_HOST = "chinaground.travel";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (OLD_HOSTS.has(url.hostname)) {
      url.hostname = NEW_HOST;
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    return env.ASSETS.fetch(request);
  },
};
