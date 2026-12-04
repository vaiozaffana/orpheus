# Storage

`@repo/storage` provides S3-compatible object storage primitives. It is not connected to an application by default.

## Rules

- Define storage environment fields in the application that uses them and update `.env.example`.
- Pass validated configuration to `createStorage`; the shared package does not read environment variables.
- Keep credentials on the server. Authorize upload/download operations before issuing signed URLs.
- Keep feature-specific object keys and upload policies with their owning feature.

```ts
import { createStorage } from "@repo/storage";

const storage = createStorage({
  accessKeyId: "access-key",
  bucket: "uploads",
  forcePathStyle: false,
  region: "ap-southeast-1",
  secretAccessKey: "secret-key",
});
await storage.putObject({ key: "uploads/example.txt", body: "hello", contentType: "text/plain" });
```

Configure endpoint and path-style options for your S3-compatible provider, and `publicBaseUrl` when public object URLs are needed.

For private R2 storage, call `readStorageConfig` with server environment values and pass the resulting `r2` configuration to `createStorage`. Use `STORAGE_BACKEND=r2`, the account S3 endpoint in `R2_ENDPOINT`, the bucket in `R2_BUCKET`, and scoped credentials in `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`. The default region is `auto`. [Cloudflare R2 S3 setup](https://developers.cloudflare.com/r2/examples/aws/aws-sdk-js-v3/)

For an offline fixture, set `STORAGE_BACKEND=fixture` and supply an isolated `STORAGE_FIXTURE_DIR`. The M1 renderer calls `createFixtureStorage` and attaches the opaque object key to a project and script revision. FastAPI checks the session and project owner before serving the MP4 from `/assets/{asset_id}/download`. It returns private, non-cacheable responses with range support. Deleting a project immediately revokes access to its renders. Artifact retention and removal require the later cleanup workflow. The fixture is available in development and test. [Local render procedure](RUNBOOK.md#render-a-local-project)
