// @vitest-environment node
import { describe, expect, it } from "vitest";
import nextConfig from "../next.config";

describe("next.config", () => {
  it("lets a 20 MB statement through the /api pass-through whole", () => {
    // Next copies a passed-through request body up to this limit (default 10 MB) and cuts the
    // rest off without an error. The API takes 20 MB plus 64 KB of form, so 21 MB is enough.
    expect(nextConfig.experimental?.proxyClientMaxBodySize).toBe("21mb");
  });

  it("waits up to 3 minutes (in milliseconds) for the API on a slow upload", () => {
    // Next's pass-through gives up after 30 s by default, and a first upload categorises the
    // whole statement in the same request.
    expect(nextConfig.experimental?.proxyTimeout).toBe(180000);
  });

  it("still passes /api/* to the API", async () => {
    const rules = await nextConfig.rewrites?.();
    expect(rules).toEqual([{ source: "/api/:path*", destination: expect.stringMatching(/\/:path\*$/) }]);
  });
});
