import { execFileSync } from "node:child_process";

type VideoProbe = {
  streams: Array<{
    codec_type: string;
    codec_name: string;
    width: number;
    height: number;
    pix_fmt: string;
    avg_frame_rate: string;
    nb_frames: string;
    duration: string;
  }>;
  format: { format_name: string };
};

export function verifyVideo(file: string, frames: number, withNarration = false) {
  const ffprobe = process.env.ORPHEUS_FFPROBE || "ffprobe";
  const ffmpeg = process.env.ORPHEUS_FFMPEG || "ffmpeg";
  const result = JSON.parse(
    execFileSync(ffprobe, ["-v", "error", "-show_format", "-show_streams", "-of", "json", file], {
      encoding: "utf8",
      timeout: 15_000,
    }),
  ) as VideoProbe;
  const [video, audio] = result.streams;
  if (
    result.streams.length !== (withNarration ? 2 : 1) ||
    (withNarration &&
      (audio?.codec_type !== "audio" ||
        audio.codec_name !== "aac" ||
        !(Math.abs(Number(audio.duration) - frames / 30) <= 0.15))) ||
    video.codec_type !== "video" ||
    video.codec_name !== "h264" ||
    video.width !== 720 ||
    video.height !== 1280 ||
    video.pix_fmt !== "yuv420p" ||
    video.avg_frame_rate !== "30/1" ||
    Number(video.nb_frames) !== frames ||
    !(Math.abs(Number(video.duration) - frames / 30) <= 1 / 30) ||
    !result.format.format_name.split(",").includes("mp4")
  ) {
    throw new Error(
      `Expected a ${frames}-frame H.264 MP4; ffprobe found ${JSON.stringify(result)}`,
    );
  }
  execFileSync(
    ffmpeg,
    ["-v", "error", "-xerror", "-i", file, "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"],
    {
      timeout: 60_000,
    },
  );
  const samples = [0.2, 1.6].map((seconds) =>
    execFileSync(
      ffmpeg,
      [
        "-v",
        "error",
        "-ss",
        String(seconds),
        "-i",
        file,
        "-frames:v",
        "1",
        "-vf",
        "scale=64:64",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-threads",
        "1",
        "pipe:1",
      ],
      { timeout: 15_000 },
    ),
  );
  for (const sample of samples) {
    if (
      sample.length !== 64 * 64 * 3 ||
      !sample.some((value, index) => Math.abs(value - sample[index % 3]) > 24)
    ) {
      throw new Error("The rendered file contains a blank or undecodable sample frame.");
    }
  }
  if (samples[0].equals(samples[1])) throw new Error("The sampled frames show no animation.");
}
