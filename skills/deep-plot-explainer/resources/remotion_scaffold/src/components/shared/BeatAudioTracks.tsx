import React from 'react';
import { Audio } from '@remotion/media';
import { staticFile } from 'remotion';
import type { TimelineBeat } from '../../data/timeline.generated';

export const BeatAudioTracks: React.FC<{
  readonly beats: readonly TimelineBeat[];
  readonly frameShift?: number;
  readonly mode?: 'all' | 'narration' | 'sfx';
  readonly sfxVolume?: number;
}> = ({ beats, frameShift = 0, mode = 'all', sfxVolume = 0.22 }) => {
  const showNarration = mode === 'all' || mode === 'narration';
  const showSfx = mode === 'all' || mode === 'sfx';

  return (
    <>
      {showNarration
        ? beats
            .filter((beat) => beat.audioFile.trim().length > 0)
            .map((beat) => (
              <Audio
                key={`nar-${beat.id}`}
                name={`VO ${beat.id}`}
                src={staticFile(beat.audioFile)}
                from={beat.startFrame + frameShift}
                durationInFrames={beat.audioDurationFrames}
              />
            ))
        : null}

      {showSfx
        ? beats
            .filter((beat) => beat.sfx !== null && beat.sfx.trim().length > 0)
            .map((beat) => (
              <Audio
                key={`sfx-${beat.id}`}
                name={`SFX ${beat.id}`}
                src={staticFile(`sfx/${beat.sfx}.wav`)}
                from={beat.startFrame + frameShift}
                durationInFrames={Math.min(45, beat.durationFrames)}
                volume={sfxVolume}
              />
            ))
        : null}
    </>
  );
};
