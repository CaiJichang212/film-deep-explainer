import React from 'react';
import { getActTimeline } from '../../timelineHelpers';
import { BeatAudioTracks } from './BeatAudioTracks';
import { ChapterProgressBar } from './ChapterProgressBar';
import { DossierBackdrop } from './DossierBackdrop';
import { SubtitleOverlay } from './SubtitleOverlay';

export const StandaloneChrome: React.FC<{
  readonly actId: string;
  readonly layer: 'underlay' | 'overlay';
  readonly watermark?: string;
}> = ({ actId, layer, watermark }) => {
  const { act, beats, captions } = getActTimeline(actId);

  if (layer === 'underlay') {
    return (
      <>
        <DossierBackdrop watermark={watermark} />
        <BeatAudioTracks beats={beats} frameShift={-act.startFrame} mode="all" />
      </>
    );
  }

  return (
    <>
      <ChapterProgressBar frameOffset={act.startFrame} />
      <SubtitleOverlay captions={captions} beats={beats} msOffset={act.startMs} />
    </>
  );
};
