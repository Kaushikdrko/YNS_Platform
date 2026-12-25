import type { FollowUp } from '@/lib/services/interview-assistant';

export function FollowUpExchange({ followUp }: { followUp: FollowUp }) {
  return (
    <div className="mt-4 space-y-2 border-t border-[#e8ded4] pt-4 text-sm leading-6 text-[#71645e]">
      <p className="font-extrabold text-[#271f1b]">Follow-up</p>
      <p className="whitespace-pre-wrap break-words">{followUp.question}</p>
      <p className="font-extrabold text-[#271f1b]">Your reply</p>
      <p className="whitespace-pre-wrap break-words">{followUp.reply_text || 'Skipped'}</p>
    </div>
  );
}
