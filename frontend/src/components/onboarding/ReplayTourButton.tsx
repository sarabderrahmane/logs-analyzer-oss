"use client";

import { useState } from "react";

import { Button } from "@/components/ui";
import { Tour } from "./Tour";
import { resetOnboarding } from "@/lib/onboarding/steps";

export function ReplayTourButton() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        type="button"
        variant="subtle"
        size="sm"
        onClick={() => {
          resetOnboarding();
          setOpen(true);
        }}
      >
        Relancer le tour
      </Button>
      {open && <Tour forceOpen initialOpen onClose={() => setOpen(false)} />}
    </>
  );
}
