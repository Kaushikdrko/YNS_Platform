import { AnswerRevisionPanel } from '@/components/practice/AnswerRevisionPanel';
import { FeedbackQuestionCard } from '@/components/practice/FeedbackQuestionCard';
import { Button } from '@/components/ui/button';
import { useInterviewAttempts } from '@/hooks/use-interview-attempts';
import type { InterviewFeedbackItem, SessionDetailResponse } from '@/lib/services/interview-assistant';

type Props = {
  session: SessionDetailResponse;
  items: InterviewFeedbackItem[];
  isScoring: boolean;
};

export function FeedbackQuestionList({ session, items, isScoring }: Props) {
  const eligibleTurns = new Set(session.status === 'completed'
    ? session.turns
      .filter((turn) => turn.evaluation_status === 'scored' && turn.evaluation && turn.answer_text.trim())
      .map((turn) => turn.turn_index)
    : []);
  const hasEligibleTurns = eligibleTurns.size > 0;
  const { loadStatus, reload, forTurn } = useInterviewAttempts(session.session_id, hasEligibleTurns);

  return (
    <>
      {hasEligibleTurns && loadStatus === 'loading' ? (
        <p role="status" className="text-sm font-semibold text-[#71645e]">Loading answer revisions…</p>
      ) : null}
      {hasEligibleTurns && loadStatus === 'error' ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p role="alert" className="text-sm font-semibold text-amber-900">Could not load answer revisions.</p>
          <Button type="button" size="sm" variant="outline" onClick={reload}>Reload revisions</Button>
        </div>
      ) : null}
      {items.map((item) => {
        const turnIndex = item.questionNumber - 1;
        const canRevise = loadStatus === 'ready' && eligibleTurns.has(turnIndex);
        const revision = canRevise ? forTurn(turnIndex) : null;
        return (
          <FeedbackQuestionCard
            key={turnIndex}
            item={item}
            isScoring={isScoring}
            hasAnswerComparison={Boolean(revision?.attempt)}
            hasSkillComparison={revision?.attempt?.evaluation_status === 'scored' && Boolean(revision.attempt.evaluation)}
            revision={revision ? <AnswerRevisionPanel key="revision" item={item} {...revision} /> : undefined}
          />
        );
      })}
    </>
  );
}
