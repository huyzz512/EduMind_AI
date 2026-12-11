"use client";
import { motion, useIsPresent } from "framer-motion";
import type { ComponentProps } from "react";

/** Exiting questions remain decorative while the next native radio group takes focus. */
export function QuestionFrame(props: ComponentProps<typeof motion.fieldset>) {
  const present = useIsPresent();
  return <motion.fieldset {...props} inert={!present} aria-hidden={!present || undefined}/>;
}
