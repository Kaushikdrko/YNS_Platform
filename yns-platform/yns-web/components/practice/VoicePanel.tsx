import { CheckCircle2, Loader2, Mic, Square, X } from 'lucide-react';

import type { Interview } from '@/hooks/use-interview-session';
import { formatTime } from '@/lib/practice-session';
import { cn } from '@/lib/utils';

export function VoicePanel({ interview, disabled, isReply }: { interview: Interview; disabled?: boolean; isReply?: boolean }) {
  const { id: assistantSessionId, isPreparingInterview, isCompleting: isCompletingSession, ended } = interview.session;
  const { status } = interview.answer;
  const text = isReply ? interview.exchange.value : interview.answer.value;
  const {
    phase: transcriptionPhase,
    elapsedSeconds: recordingElapsedSeconds,
    maxRecordingSeconds,
    error: transcriptionError,
    isRecording,
    isBusy: isTranscriptionBusy,
    isActive: isVoiceActive,
    toggle,
  } = interview.voice;
  const voiceStatusLabel =
    transcriptionPhase === 'requesting_permission'
      ? 'Requesting microphone access'
      : transcriptionPhase === 'recording'
        ? `Recording ${formatTime(recordingElapsedSeconds)} / ${formatTime(maxRecordingSeconds)}`
        : transcriptionPhase === 'uploading'
          ? 'Uploading recording securely'
          : transcriptionPhase === 'transcribing'
            ? 'Converting speech to text'
            : transcriptionPhase === 'completed'
              ? 'Transcript ready'
              : transcriptionPhase === 'error'
                ? 'Voice input needs attention'
                : 'Ready to record';
  const recordingButtonLabel = isRecording
    ? 'Stop and Transcribe'
    : isTranscriptionBusy
      ? 'Cancel Voice Input'
      : text.trim()
        ? 'Record More'
        : isReply ? 'Record Reply' : 'Record Answer';

  return (
    <div className={cn(
      'mt-4 flex flex-col gap-4 rounded-2xl border p-3 sm:flex-row sm:items-center sm:justify-between sm:p-4',
      isRecording ? 'border-rose-200 bg-rose-50' : 'border-[#f0e2d7] bg-[#fcf7f2]',
    )}>
      <div className="min-w-0 space-y-2" aria-live="polite">
        <p
          className={cn(
            'flex items-center gap-2 text-sm font-semibold',
            transcriptionPhase === 'recording' && 'text-rose-700',
            (transcriptionPhase === 'requesting_permission' ||
              transcriptionPhase === 'uploading' ||
              transcriptionPhase === 'transcribing') &&
              'text-[#992719]',
            transcriptionPhase === 'completed' && 'text-emerald-700',
            (transcriptionPhase === 'idle' || transcriptionPhase === 'error') &&
              'text-[#8a7c75]',
          )}
        >
          {isRecording ? (
            <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-rose-600" aria-hidden="true" />
          ) : isTranscriptionBusy ? (
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
          ) : transcriptionPhase === 'completed' ? (
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          ) : (
            <Mic className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          )}
          {voiceStatusLabel}
        </p>
        {transcriptionPhase === 'completed' ? (
          <p className="max-w-md text-sm font-semibold text-[#8a7c75]">
            Review and edit the transcript before sending your {isReply ? 'reply' : 'answer'}.
          </p>
        ) : null}
        {!assistantSessionId && !isPreparingInterview ? (
          <p className="max-w-md text-sm font-semibold text-amber-700">
            Voice input requires an active AI interview session.
          </p>
        ) : null}
        {transcriptionError ? (
          <p className="max-w-md text-sm font-semibold text-rose-700">{transcriptionError}</p>
        ) : null}
      </div>

      <button
        type="button"
        onClick={toggle}
        disabled={
          disabled ||
          ended !== null ||
          isCompletingSession ||
          status === 'saving' ||
          isPreparingInterview ||
          (!assistantSessionId && !isVoiceActive)
        }
        className={cn(
          'inline-flex min-h-12 w-full shrink-0 items-center justify-center gap-3 rounded-full border py-2 pl-2 pr-5 text-sm font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ad2d1f] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none sm:w-auto',
          isRecording
            ? 'border-rose-700 bg-rose-700 text-white shadow-[0_4px_14px_rgba(190,18,60,0.20)] hover:bg-rose-800'
            : isTranscriptionBusy
              ? 'border-[#d8c9bc] bg-white text-[#71645e] hover:bg-[#f5efe8]'
              : 'border-[#ad2d1f] bg-[#ad2d1f] text-white shadow-[0_4px_14px_rgba(173,45,31,0.22)] hover:bg-[#992719] hover:shadow-[0_6px_18px_rgba(173,45,31,0.28)]',
        )}
      >
        <span className={cn(
          'flex h-8 w-8 shrink-0 items-center justify-center rounded-full',
          isTranscriptionBusy ? 'bg-[#f5efe8]' : 'bg-white/15',
          isRecording && 'motion-safe:animate-pulse',
        )}>
          {isRecording ? (
            <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
          ) : isTranscriptionBusy ? (
            <X className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Mic className="h-4 w-4" aria-hidden="true" />
          )}
        </span>
        {recordingButtonLabel}
      </button>
    </div>
  );
}
