"""Combine rendered evidence frames and local synthesized narration with ffmpeg."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import wave

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / 'tmp' / 'materials'
OUT = ROOT / 'submission'


def stamp(seconds):
    ms = round(seconds * 1000)
    return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}'


def main():
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise SystemExit('Install ffmpeg to build the optional evidence video.')
    scenes = json.loads((TMP / 'narration.json').read_text(encoding='utf-8'))
    clips, subtitles, elapsed = [], [], 0.0
    for index, scene in enumerate(scenes):
        wav = TMP / f'scene-{index:02d}.wav'
        with wave.open(str(wav), 'rb') as audio:
            duration = audio.getnframes() / audio.getframerate() + 1.2
        clip = TMP / f'clip-{index:02d}.mp4'
        subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-loop', '1', '-i', str(TMP / f'scene-{index:02d}.png'),
                        '-i', str(wav), '-t', f'{duration:.3f}', '-vf', 'fps=25,format=yuv420p', '-c:v', 'libx264',
                        '-preset', 'fast', '-tune', 'stillimage', '-crf', '21', '-c:a', 'aac', '-b:a', '128k',
                        '-af', 'apad=pad_dur=1.2', '-movflags', '+faststart', str(clip)], check=True)
        clips.append(f"file '{clip.name}'")
        # Phrase-level captions, with time proportional to words, are stored as a separate SRT.
        phrases = [p.strip() + '.' for p in scene['narration'].split('.') if p.strip()]
        total_words = sum(len(p.split()) for p in phrases)
        point = elapsed
        for phrase in phrases:
            end = point + (duration - 1.2) * len(phrase.split()) / total_words
            subtitles.append(f'{len(subtitles)+1}\n{stamp(point)} --> {stamp(end)}\n{phrase}\n')
            point = end
        elapsed += duration
        print(f'Rendered scene {index+1}/{len(scenes)} ({duration:.1f}s)', flush=True)
    playlist = TMP / 'concat.txt'
    playlist.write_text('\n'.join(clips) + '\n', encoding='utf-8')
    destination = OUT / 'GreenButWrong_Evidence_Walkthrough.mp4'
    subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '1', '-i', str(playlist),
                    '-c', 'copy', '-movflags', '+faststart', str(destination)], check=True)
    (OUT / 'GreenButWrong_Evidence_Walkthrough.srt').write_text('\n'.join(subtitles), encoding='utf-8')
    print(json.dumps({'video': str(destination), 'seconds': round(elapsed, 2), 'narration': 'local Windows speech synthesis',
                      'type': 'recorded JSON evidence walkthrough, not a browser recording'}, indent=2))


if __name__ == '__main__':
    main()
