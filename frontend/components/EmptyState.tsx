import { CardButton } from "./ui/CardButton";

interface Props {
  hasMeetings: boolean;
  suggestions: string[];
  onPick: (question: string) => void;
  disabled: boolean;
}

export function EmptyState({ hasMeetings, suggestions, onPick, disabled }: Props) {
  return (
    <div className="mt-[4vh] text-center sm:mt-[12vh]">
      <h2 className="text-xl font-semibold tracking-tight text-balance sm:text-2xl">What do you need from your meetings?</h2>
      <p className="mx-auto mt-2 max-w-md text-sm text-muted">
        {hasMeetings
          ? "Ask in plain language. Pick a meeting from the library to narrow the question, or ask across all of them."
          : "Upload a transcript with speaker names and timestamps, or load the sample meetings from the library."}
      </p>
      {hasMeetings && (
        <ul aria-label="Suggested questions" className="mx-auto mt-6 grid max-w-xl gap-2 sm:grid-cols-2">
          {suggestions.map((question) => (
            <li key={question} className="flex">
              <CardButton disabled={disabled} onClick={() => onPick(question)}>
                {question}
              </CardButton>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
