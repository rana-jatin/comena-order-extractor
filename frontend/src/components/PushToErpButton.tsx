interface PushToErpButtonProps {
  disabled: boolean;
  pushing: boolean;
  onClick: () => void;
}

export function PushToErpButton({ disabled, pushing, onClick }: PushToErpButtonProps) {
  return (
    <button
      type="button"
      className="primary-button"
      disabled={disabled || pushing}
      aria-busy={pushing}
      onClick={onClick}
    >
      {pushing ? "Pushing…" : "Push to ERP"}
    </button>
  );
}
