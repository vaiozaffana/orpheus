import { resolveConfig } from "vite";
import { describe, expect, it, vi } from "vitest";
import { parseWebEnv } from "./config";

describe("web configuration", () => {
  it("defaults to the same-origin path and accepts a configured legacy API origin", () => {
    expect(parseWebEnv({}).VITE_API_URL).toBe("/api");
    expect(parseWebEnv({ VITE_API_URL: "https://api.example.test" }).VITE_API_URL).toBe(
      "https://api.example.test",
    );
  });

  it("rejects invalid public API URLs", () => {
    expect(() => parseWebEnv({ VITE_API_URL: "invalid" })).toThrow();
    expect(() => parseWebEnv({ VITE_API_URL: "ftp://example.com" })).toThrow();
  });
});

it("defaults to the Moon API port and accepts a dedicated proxy override", async () => {
  vi.stubEnv("API_PORT", "8800");
  vi.stubEnv("API_PROXY_PORT", "");
  try {
    const defaults = await resolveConfig({}, "serve");
    expect(Object.values(defaults.server.proxy ?? {})).toContainEqual(
      expect.objectContaining({ target: "http://127.0.0.1:8000" }),
    );

    vi.stubEnv("API_PROXY_PORT", "8801");
    const overridden = await resolveConfig({}, "serve");
    expect(Object.values(overridden.server.proxy ?? {})).toContainEqual(
      expect.objectContaining({ target: "http://127.0.0.1:8801" }),
    );
  } finally {
    vi.unstubAllEnvs();
  }
});
