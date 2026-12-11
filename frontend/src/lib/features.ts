/**
 * Revised client scope: a staff-managed digital identity platform. The earlier commercial features (orders, payments,
 * pricing, invoices, refunds, shipping, printing operators, company self-service) and public self-registration are
 * switched off unless these build-time flags are set. Keep them in step with the backend's COMMERCE_ENABLED and
 * PUBLIC_SIGNUP_ENABLED (the backend refuses the routes either way).
 */
export const COMMERCE_ENABLED = process.env.NEXT_PUBLIC_COMMERCE_ENABLED === "true";
export const PUBLIC_SIGNUP_ENABLED = process.env.NEXT_PUBLIC_PUBLIC_SIGNUP_ENABLED === "true";
