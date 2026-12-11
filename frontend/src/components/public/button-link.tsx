import type { VariantProps } from "class-variance-authority";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Variants = VariantProps<typeof buttonVariants>;

/** A real link (role=link) styled as a button. Use for navigation instead of <Button render={<Link/>}>. */
export function ButtonLink({ variant, size, className, ...props }: React.ComponentProps<typeof Link> & Variants) {
  return <Link className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}

/** A plain anchor (downloads, external URLs) styled as a button. */
export function ButtonA({ variant, size, className, ...props }: React.ComponentProps<"a"> & Variants) {
  return <a className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
