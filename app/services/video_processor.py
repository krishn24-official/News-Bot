# import yt_dlp
# import subprocess
# import os


# def is_youtube(url):
#     return "youtube.com" in url or "youtu.be" in url


# # 🎥 Download video
# def download_video(url, output="raw.mp4"):
#     ydl_opts = {
#         # ✅ BEST FIX
#         'format': 'bestvideo[ext=mp4][height<=720]+bestaudio[ext=m4a]/best[ext=mp4][height<=720]',
        
#         'outtmpl': output,
#         'quiet': False,          # 🔥 show logs (important for debugging)
#         'noplaylist': True,
#         'merge_output_format': 'mp4'
#     }

#     with yt_dlp.YoutubeDL(ydl_opts) as ydl:
#         ydl.download([url])

#     return output


# # ⏱ Get duration using ffprobe
# def get_duration(path):
#     result = subprocess.run(
#         [
#             "ffprobe",
#             "-v", "error",
#             "-show_entries", "format=duration",
#             "-of", "default=noprint_wrappers=1:nokey=1",
#             path
#         ],
#         stdout=subprocess.PIPE,
#         stderr=subprocess.STDOUT
#     )

#     return float(result.stdout)


# # 🎯 Smart clip duration
# def choose_duration(duration):
#     if duration <= 60:
#         return duration
#     elif duration <= 180:
#         return 60
#     else:
#         return 90


# # ✂️ Trim video
# def trim_video(input_path, output_path, max_duration):
#     subprocess.run(
#         [
#             "ffmpeg",
#             "-i", input_path,
#             "-t", str(max_duration),
#             "-c", "copy",
#             output_path
#         ],
#         stdout=subprocess.DEVNULL,
#         stderr=subprocess.DEVNULL
#     )

#     return output_path


# # 🧹 Cleanup
# def cleanup(*files):
#     for f in files:
#         if f and os.path.exists(f):
#             os.remove(f)