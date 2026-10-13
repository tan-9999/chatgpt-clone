import { NewChat } from "@/components/NewChat";

// The chat layout shows "Loading…" until the client-side auth check finishes,
// so this segment can't be validated for instant navigation. Opt out explicitly.
export const instant = false;

export default function Page() {
  return <NewChat />;
}
