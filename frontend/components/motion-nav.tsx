"use client";
import { Children, cloneElement, isValidElement, useId, type ComponentProps } from "react";
import { LayoutGroup, motion } from "framer-motion";
import { useLibraryMotion, workspaceEase } from "@/components/library-motion";

/** Shared-layout pills live inside native links; no measurement observers needed. */
export function MotionNav({ children, className = "", pillId, ...props }: ComponentProps<"nav"> & { pillId: "active-nav-pill" | "doc-tab-pill" }) {
  const scope = useId();
  const reduced = useLibraryMotion();
  const links = (nodes: React.ReactNode): React.ReactNode => Children.map(nodes, child => {
    if (!isValidElement<{ children?: React.ReactNode; "aria-current"?: string }>(child)) return child;
    if (child.props["aria-current"] !== "page") {
      return child.props.children ? cloneElement(child, { children: links(child.props.children) }) : child;
    }
    return cloneElement(child, {}, <>
      <motion.span layoutId={pillId} aria-hidden="true" className="edm-sliding-pill"
        transition={{ duration: reduced ? 0 : .25, ease: workspaceEase }}/>
      {child.props.children}
    </>);
  });
  return <LayoutGroup id={scope}><nav {...props} className={`edm-motion-nav ${className}`}>{links(children)}</nav></LayoutGroup>;
}
