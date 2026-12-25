import { FollowUpExchange } from '@/components/practice/FollowUpExchange';
import { skillName, type EvaluationDimension, type InterviewFeedbackItem } from '@/lib/services/interview-assistant';
import type { Attempt } from '@/lib/services/interview-attempts';

function SkillFeedback({ label, dimension, showScore }: {
  label: string;
  dimension?: EvaluationDimension;
  showScore: boolean;
}) {
  return (
    <div className="min-w-0 space-y-1 break-words text-sm leading-6 text-[#71645e]">
      <p className="font-bold text-[#271f1b]">
        {label}{showScore && dimension ? ` (${dimension.score}/5)` : null}
      </p>
      <p>{dimension?.rationale ?? 'This skill was not scored for this answer.'}</p>
      {dimension?.quote ? (
        <blockquote className="border-l-2 border-[#ad2d1f]/40 pl-3">“{dimension.quote}”</blockquote>
      ) : null}
    </div>
  );
}

export function AnswerRevisionComparison({ item, attempt }: { item: InterviewFeedbackItem; attempt: Attempt }) {
  const evaluation = attempt.evaluation_status === 'scored' ? attempt.evaluation : null;
  const originalSkills = new Map(item.dimensions.map((dimension) => [dimension.name, dimension]));
  const revisedSkills = new Map(evaluation?.dimensions.map((dimension) => [dimension.name, dimension]));
  const skillNames = new Set([...originalSkills.keys(), ...revisedSkills.keys()]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-2">
        <div className="min-w-0 rounded-lg border border-[#e8ded4] bg-[#faf7f2] p-4">
          <h4 className="text-sm font-extrabold text-[#271f1b]">Original answer</h4>
          <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-[#71645e]">{item.userAnswer}</p>
          {item.followUp ? <FollowUpExchange followUp={item.followUp} /> : null}
        </div>
        <div className="min-w-0 rounded-lg border border-[#ead8cc] bg-[#fff1e9]/60 p-4">
          <h4 className="text-sm font-extrabold text-[#271f1b]">Revised answer</h4>
          <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-[#71645e]">{attempt.answer_text}</p>
        </div>
      </div>

      {evaluation && skillNames.size > 0 ? (
        <div>
          <h4 className="text-sm font-extrabold text-[#271f1b]">Feedback by skill</h4>
          <ul className="mt-2 divide-y divide-[#e8ded4]">
            {[...skillNames].map((name) => {
              const original = originalSkills.get(name);
              const revised = revisedSkills.get(name);
              const change = Object.hasOwn(attempt.skill_changes, name) ? attempt.skill_changes[name] : undefined;
              const showChange = Boolean(original && revised && typeof change === 'number' && change !== 0);
              return (
                <li key={name} className="space-y-2 py-3">
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <p className="text-sm font-extrabold text-[#271f1b]">{skillName(name)}</p>
                    {showChange && typeof change === 'number' ? (
                      <p className="text-xs font-semibold text-[#71645e]">
                        {change > 0 ? '+' : ''}{change} {Math.abs(change) === 1 ? 'point' : 'points'} on this answer
                      </p>
                    ) : null}
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    <SkillFeedback label="Original" dimension={original} showScore={showChange} />
                    <SkillFeedback label="Revision" dimension={revised} showScore={showChange} />
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {evaluation?.notable_gaps.length ? (
        <div className="rounded-lg bg-[#faf7f2] p-4 text-sm leading-6 text-[#71645e]">
          <h4 className="font-extrabold text-[#271f1b]">Next steps for this answer</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {evaluation.notable_gaps.map((tip, index) => <li key={index} className="break-words">{tip}</li>)}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
