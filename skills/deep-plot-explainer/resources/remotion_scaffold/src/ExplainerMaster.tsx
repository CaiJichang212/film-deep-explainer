import React from 'react';
import { Track } from 'remotion';
import { Act0OpeningHook } from './components/scenes/Act0OpeningHook';
import { BeatAudioTracks } from './components/shared/BeatAudioTracks';
import { ChapterProgressBar } from './components/shared/ChapterProgressBar';
import { DossierBackdrop } from './components/shared/DossierBackdrop';
import { SubtitleOverlay } from './components/shared/SubtitleOverlay';
import {
  TIMELINE_ACTS,
  TIMELINE_BEATS,
  TIMELINE_CAPTIONS,
} from './data/timeline.generated';

const [act0] = TIMELINE_ACTS;

export const ExplainerMaster: React.FC = () => {
  return (
    <>
      <DossierBackdrop />

      <Track name="Acts">
        <Act0OpeningHook
          name={`01 ${act0.title}`}
          from={act0.startFrame}
          durationInFrames={act0.durationFrames}
          standalone={false}
        />
      </Track>

      <Track name="Narration">
        <BeatAudioTracks beats={TIMELINE_BEATS} mode="narration" />
      </Track>

      <Track name="SFX">
        <BeatAudioTracks beats={TIMELINE_BEATS} mode="sfx" />
      </Track>

      <ChapterProgressBar frameOffset={0} />
      <SubtitleOverlay captions={TIMELINE_CAPTIONS} beats={TIMELINE_BEATS} msOffset={0} />
    </>
  );
};
