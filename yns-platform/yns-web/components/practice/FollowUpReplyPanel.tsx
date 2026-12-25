import { useEffect, useRef } from 'react';

import { VoicePanel } from '@/components/practice/VoicePanel';
import type { Interview } from '@/hooks/use-interview-session';
import { ANSWER_COUNTER_FROM, ANSWER_LIMIT, answerLength } from '@/lib/interview-answers';

export function FollowUpReplyPanel({ interview }: { interview: Interview }) {
  const { open, value, change, notice, canReply, canSkipReply, sendReply, activity } = interview.exchange;
  const replyRef = useRef<HTMLTextAreaElement>(null);
  const length = answerLength(value);
  const overLimit = length > ANSWER_LIMIT;
  const isSaving = activity === 'replying';

  useEffect(() => {
    replyRef.current?.focus();
  }, [interview.question.number, open?.question]);

  return (
    <div className="mt-5 space-y-3 border-t border-[#e8ded4] pt-5">
      <p className="text-sm font-extrabold text-[#ad2d1f]">Follow-up</p>
      <h3 id="follow-up-question" className="whitespace-pre-wrap break-words text-lg font-semibold leading-7 text-[#271f1b]">
        {open?.question}
      </h3>
      <label htmlFor="follow-up-reply" className="block text-sm font-extrabold text-[#271f1b]">Your reply</label>
      <textarea
        ref={replyRef}
        id="follow-up-reply"
        aria-describedby="follow-up-question"
        aria-invalid={overLimit}
        value={value}
        readOnly={isSaving || interview.session.isCompleting || interview.session.ended !== null}
        onChange={(event) => change(event.target.value)}
        placeholder="Type your reply or use the microphone..."
        className="min-h-36 w-full resize-y rounded-xl border border-[#e8ded4] bg-[#fdfbf8] p-4 text-sm leading-6 text-[#443730] outline-none focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100"
      />
      {length >= ANSWER_COUNTER_FROM ? (
        <p className={`text-right text-xs font-bold ${overLimit ? 'text-rose-700' : 'text-[#8a7c75]'}`}>
          {length.toLocaleString('en-US')} / {ANSWER_LIMIT.toLocaleString('en-US')} characters
        </p>
      ) : null}
      {notice ? <p role="alert" className="text-sm font-semibold text-rose-700">{notice.text}</p> : null}
      <VoicePanel interview={interview} disabled={isSaving} isReply />
      <div className="flex flex-wrap justify-between gap-3">
        <button
          type="button"
          onClick={() => void sendReply(true)}
          disabled={!canSkipReply}
          className="rounded-full px-4 py-2 text-sm font-extrabold text-[#71645e] hover:bg-[#f5efe8] disabled:opacity-50"
        >
          Skip
        </button>
        <button
          type="button"
          onClick={() => void sendReply(false)}
          disabled={!canReply}
          className="rounded-full bg-[#ad2d1f] px-6 py-2 text-sm font-extrabold text-white hover:bg-[#992719] disabled:opacity-50"
        >
          {isSaving ? 'Saving...' : 'Reply'}
        </button>
      </div>
    </div>
  );
}
