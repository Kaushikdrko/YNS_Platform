/** The local demo (docker-compose.demo.yml). Firebase keeps `demo-` projects away from real services. */
export function isDemo() {
  return (process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID ?? '').startsWith('demo-');
}

/** The seeded interview whose feedback came from the real AI: RECORDED_SESSION_ID in yns-api/demo/seed.py. */
const RECORDED_SESSION_ID = '00000000-0000-4000-8000-0000000000aa';

export function isRecordedInterview(path: string | null) {
  return (path ?? '').split('/').includes(RECORDED_SESSION_ID);
}
