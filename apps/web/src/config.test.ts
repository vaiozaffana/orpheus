import { describe, expect, it } from "vitest";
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
