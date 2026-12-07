import { verifyVideo } from "./quality.ts";

const [file, duration, audio] = process.argv.slice(2);
const frames = Number(duration);
if (!file || (frames !== 900 && frames !== 1800)) {
  throw new Error("Usage: verify <video.mp4> <900|1800>");
}
verifyVideo(file, frames, audio === "uploaded");
