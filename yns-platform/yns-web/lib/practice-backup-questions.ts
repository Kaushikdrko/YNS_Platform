import type { InterviewQuestion, PracticeMode } from '@/lib/practice-session';

// Backup questions, shown when there are no generated ones.
export const questionsByMode: Record<PracticeMode, InterviewQuestion[]> = {
  behavioral: [
    { id: 'behavioral-1', mode: 'behavioral', question: 'Tell me about yourself.' },
    { id: 'behavioral-2', mode: 'behavioral', question: 'Describe a time you worked on a team project.' },
    { id: 'behavioral-3', mode: 'behavioral', question: 'Tell me about a time you faced a challenge and how you handled it.' },
    { id: 'behavioral-4', mode: 'behavioral', question: 'What are your strengths and weaknesses?' },
    { id: 'behavioral-5', mode: 'behavioral', question: 'Why are you interested in this role?' },
  ],
  technical: [
    { id: 'technical-1', mode: 'technical', question: 'Tell me about a technical project you built and the main challenge you faced.' },
    { id: 'technical-2', mode: 'technical', question: 'How would you design a simple API for an interview practice platform?' },
    { id: 'technical-3', mode: 'technical', question: 'Explain the difference between authentication and authorization.' },
    { id: 'technical-4', mode: 'technical', question: 'How would you debug a slow database query?' },
    { id: 'technical-5', mode: 'technical', question: 'Describe how you would handle errors in a production application.' },
  ],
  resume: [
    { id: 'resume-1', mode: 'resume', question: 'Walk me through the most important project on your resume.' },
    { id: 'resume-2', mode: 'resume', question: 'What was your specific contribution to that project?' },
    { id: 'resume-3', mode: 'resume', question: 'What technologies did you use and why?' },
    { id: 'resume-4', mode: 'resume', question: 'What would you improve if you rebuilt it?' },
    { id: 'resume-5', mode: 'resume', question: 'How did you measure success?' },
  ],
  job_posting: [
    { id: 'job-posting-1', mode: 'job_posting', question: 'Why are you interested in this company and role?' },
    { id: 'job-posting-2', mode: 'job_posting', question: 'Which skills from the job description match your background?' },
    { id: 'job-posting-3', mode: 'job_posting', question: 'Tell me about a project that relates to this position.' },
    { id: 'job-posting-4', mode: 'job_posting', question: 'What would make you successful in this role?' },
    { id: 'job-posting-5', mode: 'job_posting', question: 'What questions would you ask the interviewer?' },
  ],
  general: [
    { id: 'general-1', mode: 'general', question: 'Tell me about yourself.' },
    { id: 'general-2', mode: 'general', question: 'Tell me about a technical project you built and the main challenge you faced.' },
    { id: 'general-3', mode: 'general', question: 'Describe a time you worked on a team project.' },
    { id: 'general-4', mode: 'general', question: 'How would you debug a slow database query?' },
    { id: 'general-5', mode: 'general', question: 'Why are you interested in this role?' },
  ],
};
