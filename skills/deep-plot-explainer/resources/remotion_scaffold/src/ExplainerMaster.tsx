import React from 'react';
import { Sequence, Track } from 'remotion';
import { ACT_SCENE_COMPONENTS } from './Root';
import { BeatAudioTracks } from './components/shared/BeatAudioTracks';
import { ChapterProgressBar } from './components/shared/ChapterProgressBar';
import { DossierBackdrop } from './components/shared/DossierBackdrop';
import { SubtitleOverlay } from './components/shared/SubtitleOverlay';
import {
  TIMELINE_ACTS,
  TIMELINE_BEATS,
  TIMELINE_CAPTIONS,
} from './data/timeline.generated';

export const ExplainerMaster: React.FC = () => {
  if (TIMELINE_ACTS.length === 0) {
    throw new Error('TIMELINE_ACTS is empty; expected at least one act.');
  }

  return (
    <>
      <DossierBackdrop />

      <Track name="Acts">
        {TIMELINE_ACTS.map((act, idx) => {
          const SceneComponent = ACT_SCENE_COMPONENTS[act.act];
          if (!SceneComponent) {
            throw new Error(
              `Missing scene component for act "${act.act}" in ACT_SCENE_COMPONENTS.`,
            );
          }
          return (
            <Sequence
              key={act.act}
              name={`${String(idx + 1).padStart(2, '0')} ${act.title}`}
              from={act.startFrame}
              durationInFrames={act.durationFrames}
            >
              <SceneComponent standalone={false} actId={act.act} />
            </Sequence>
          );
        })}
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
