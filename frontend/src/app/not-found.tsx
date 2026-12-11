
import { Logo } from "@/components/app/common";
import { ButtonLink } from "@/components/public/button-link";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col">
      <div className="px-4 py-4"><Logo /></div>
      <main id="main" className="flex flex-1 items-center justify-center px-4 pb-16">
        <div className="max-w-md text-center">
          <p className="text-sm font-semibold text-gold-ink">404</p>
          <h1 className="mt-2 text-2xl font-semibold">Page not found</h1>
          <p className="mt-2 text-muted-foreground">The page you are looking for does not exist or has moved.</p>
          <ButtonLink className="mt-6" href="/">Back to home</ButtonLink>
        </div>
      </main>
    </div>
  );
}
