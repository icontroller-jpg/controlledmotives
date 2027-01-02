
import { DurableObject } from "cloudflare:workers";

const IDLE_TIMEOUT = 5 * 60 * 1000;
const CONTAINER_PORT = 8000;
const STARTUP_ATTEMPTS = 100;
const STARTUP_RETRY_DELAY = 200;
const STARTUP_REQUEST_TIMEOUT = 1000;

const ALLOWED_ORIGINS = new Set([
  "https://controlledmotives.com",
  "https://www.controlledmotives.com",
]);

const ALLOWED_METHODS = [
  "GET",
  "POST",
  "PUT",
  "PATCH",
  "DELETE",
  "OPTIONS",
];

const ALLOWED_HEADERS = [
  "accept",
  "authorization",
  "content-type",
  "origin",
  "user-agent",
  "x-csrftoken",
  "x-requested-with",

  // Controlled Motives custom headers
  "x-room-session",
  "idempotency-key",
  "x-cm-key-id",
  "x-cm-timestamp",
  "x-cm-nonce",
  "x-cm-signature",
];


function corsHeaders(origin) {
  const headers = new Headers();

  headers.set("Vary", "Origin");

  if (ALLOWED_ORIGINS.has(origin)) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Access-Control-Allow-Credentials", "true");
    headers.set(
      "Access-Control-Allow-Methods",
      ALLOWED_METHODS.join(", ")
    );
    headers.set(
      "Access-Control-Allow-Headers",
      ALLOWED_HEADERS.join(", ")
    );
    headers.set("Access-Control-Max-Age", "86400");
  }

  return headers;
}

function preflightResponse(request) {
  const origin = request.headers.get("Origin") || "";

  if (!ALLOWED_ORIGINS.has(origin)) {
    return new Response("Origin not allowed", {
      status: 403,
    });
  }

  const requestedMethod = request.headers.get(
    "Access-Control-Request-Method"
  );

  if (
    requestedMethod &&
    !ALLOWED_METHODS.includes(requestedMethod.toUpperCase())
  ) {
    return new Response("Method not allowed", {
      status: 405,
      headers: corsHeaders(origin),
    });
  }

  const requestedHeaders = (
    request.headers.get("Access-Control-Request-Headers") || ""
  )
    .split(",")
    .map((header) => header.trim().toLowerCase())
    .filter(Boolean);

  const allowedHeaderSet = new Set(ALLOWED_HEADERS);

  if (
    requestedHeaders.some(
      (header) => !allowedHeaderSet.has(header)
    )
  ) {
    return new Response("Request header not allowed", {
      status: 403,
      headers: corsHeaders(origin),
    });
  }

  return new Response(null, {
    status: 204,
    headers: corsHeaders(origin),
  });
}

function addCors(response, origin) {
  const headers = new Headers(response.headers);
  const cors = corsHeaders(origin);

  for (const [key, value] of cors.entries()) {
    headers.set(key, value);
  }

  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

// ─────────────────────────────────────────────────────────────
// DURABLE OBJECT
// ─────────────────────────────────────────────────────────────

export class Backend extends DurableObject {
  starting;
  monitoring;

  constructor(ctx, env) {
    super(ctx, env);

    const container = ctx.container;

    if (container.running) {
      void ctx.blockConcurrencyWhile(async () => {
        await container.setInactivityTimeout(IDLE_TIMEOUT);
      });

      this.observeExit();
    }
  }

  // ───────────────────────────────────────────────────────────
  // REQUEST FORWARDING
  // ───────────────────────────────────────────────────────────

  async fetch(request) {
    this.starting ??= this.startContainer().finally(() => {
      this.starting = undefined;
    });

    await this.starting;

    const originalUrl = new URL(request.url);
    const url = new URL(request.url);

    url.protocol = "http:";
    url.host = "container";

    const forwarded = new Request(url, request);

    forwarded.headers.delete("host");

    forwarded.headers.set(
      "x-forwarded-proto",
      originalUrl.protocol.slice(0, -1)
    );

    try {
      return await this.ctx.container
        .getTcpPort(CONTAINER_PORT)
        .fetch(forwarded);
    } catch (error) {
      console.error(
        "Django container request forwarding failed:",
        error
      );

      throw error;
    }
  }

  // ───────────────────────────────────────────────────────────
  // CONTAINER STARTUP
  // ───────────────────────────────────────────────────────────

  async startContainer() {
    const container = this.ctx.container;

    if (!this.env.DATABASE_URL) {
      throw new Error("DATABASE_URL Worker secret is missing");
    }

    if (!this.env.SECRET_KEY) {
      throw new Error("SECRET_KEY Worker secret is missing");
    }

          console.log("DESK_ENV_CHECK", {
        deskLinkKeyLength: String(this.env.DESK_LINK_KEY || "").length,
        deskS3BucketConfigured: Boolean(this.env.DESK_S3_BUCKET),
        awsAccessKeyConfigured: Boolean(this.env.AWS_ACCESS_KEY_ID),
        awsSecretConfigured: Boolean(this.env.AWS_SECRET_ACCESS_KEY),
      });

    if (!container.running) {
      const containerEnv = {
        DJANGO_ENV: "production",
        DATABASE_URL: this.env.DATABASE_URL,
        SECRET_KEY: this.env.SECRET_KEY,
        DEBUG: "False",

        GOOGLE_CLIENT_ID: this.env.GOOGLE_CLIENT_ID,
        GOOGLE_CLIENT_SECRET: this.env.GOOGLE_CLIENT_SECRET,

        FRONTEND_URL: this.env.FRONTEND_URL,
        API_URL: this.env.API_URL,
        SECURE_SSL_REDIRECT: this.env.SECURE_SSL_REDIRECT,
        NUM_PROXIES: this.env.NUM_PROXIES,

        EMAIL_HOST: this.env.EMAIL_HOST,
        EMAIL_PORT: this.env.EMAIL_PORT,
        EMAIL_USE_TLS: this.env.EMAIL_USE_TLS,
        EMAIL_HOST_USER: this.env.EMAIL_HOST_USER,
        EMAIL_HOST_PASSWORD: this.env.EMAIL_HOST_PASSWORD,
        DEFAULT_FROM_EMAIL: this.env.DEFAULT_FROM_EMAIL,

        AWS_ACCESS_KEY_ID: this.env.AWS_ACCESS_KEY_ID,
        AWS_SECRET_ACCESS_KEY: this.env.AWS_SECRET_ACCESS_KEY,
        AWS_STORAGE_BUCKET_NAME:
          this.env.AWS_STORAGE_BUCKET_NAME || "controlledmotives",
        AWS_S3_REGION_NAME:
          this.env.AWS_S3_REGION_NAME || "us-east-005",
        AWS_S3_ENDPOINT_URL:
          this.env.AWS_S3_ENDPOINT_URL ||
          "https://s3.us-east-005.backblazeb2.com",

        USE_CLOUDINARY: this.env.USE_CLOUDINARY || "false",
        CLOUDINARY_URL: this.env.CLOUDINARY_URL,

        DESK_LINK_KEY: this.env.DESK_LINK_KEY,
        DESK_PRIVATE_ROOT: this.env.DESK_PRIVATE_ROOT,
        DESK_S3_BUCKET: this.env.DESK_S3_BUCKET,

        PEXELS_API_KEY: this.env.PEXELS_API_KEY,
        PINATA_JWT: this.env.PINATA_JWT,

        PLATFORM_WALLET_PRIVATE_KEY:
          this.env.PLATFORM_WALLET_PRIVATE_KEY,
        PLATFORM_WALLET_ADDRESS:
          this.env.PLATFORM_WALLET_ADDRESS,
        INFURA_WSS_URL: this.env.INFURA_WSS_URL,
        TOKEN_CONTRACT_ADDRESS:
          this.env.TOKEN_CONTRACT_ADDRESS,
        NFT_CONTRACT_ADDRESS:
          this.env.NFT_CONTRACT_ADDRESS,
        ETHEREUM_RPC_URL: this.env.ETHEREUM_RPC_URL,

        PAYNOW_INTEGRATION_ID:
          this.env.PAYNOW_INTEGRATION_ID,
        PAYNOW_INTEGRATION_KEY:
          this.env.PAYNOW_INTEGRATION_KEY,
        PAYNOW_MERCHANT_LOGIN_EMAIL:
          this.env.PAYNOW_MERCHANT_LOGIN_EMAIL,

        PLUSPESA_BASE_URL: this.env.PLUSPESA_BASE_URL,
        PLUSPESA_PUBLIC_KEY: this.env.PLUSPESA_PUBLIC_KEY,
        PLUSPESA_SECRET_KEY: this.env.PLUSPESA_SECRET_KEY,
        PLUSPESA_CALLBACK_SECRET:
          this.env.PLUSPESA_CALLBACK_SECRET,
        PLUSPESA_USD_TZS_RATE:
          this.env.PLUSPESA_USD_TZS_RATE,
        PLUSPESA_PROMPT_TTL_SECONDS:
          this.env.PLUSPESA_PROMPT_TTL_SECONDS,

        BINANCE_PAY_ENABLED: this.env.BINANCE_PAY_ENABLED,
        BINANCE_PAY_API_KEY: this.env.BINANCE_PAY_API_KEY,
        BINANCE_PAY_SECRET_KEY:
          this.env.BINANCE_PAY_SECRET_KEY,
        BINANCE_API_KEY: this.env.BINANCE_API_KEY,
        BINANCE_API_SECRET: this.env.BINANCE_API_SECRET,

        RAZORPAY_KEY_ID: this.env.RAZORPAY_KEY_ID,
        RAZORPAY_KEY_SECRET: this.env.RAZORPAY_KEY_SECRET,
        RAZORPAYX_ACCOUNT_NUMBER:
          this.env.RAZORPAYX_ACCOUNT_NUMBER,
        RAZORPAYX_WEBHOOK_SECRET:
          this.env.RAZORPAYX_WEBHOOK_SECRET,

        RESEND_API_KEY: this.env.RESEND_API_KEY,
        MOONPAY_API_KEY: this.env.MOONPAY_API_KEY,
        MOONPAY_SECRET_KEY: this.env.MOONPAY_SECRET_KEY,
        MOONPAY_WEBHOOK_KEY: this.env.MOONPAY_WEBHOOK_KEY,
        STRIPE_SECRET_KEY: this.env.STRIPE_SECRET_KEY,

        ADMIN_URL: this.env.ADMIN_URL,
      };

      const cleanEnv = Object.fromEntries(
        Object.entries(containerEnv).filter(
          ([, value]) => value !== undefined && value !== null
        )
      );

      const cloudinaryRequested = [
        "true",
        "1",
        "yes",
        "on",
      ].includes(
        String(cleanEnv.USE_CLOUDINARY).trim().toLowerCase()
      );

      if (
        cloudinaryRequested &&
        !cleanEnv.CLOUDINARY_URL
      ) {
        console.error(
          "CONFIG ERROR: Cloudinary enabled without CLOUDINARY_URL. Using B2."
        );
      }

      cleanEnv.USE_CLOUDINARY =
        cloudinaryRequested && cleanEnv.CLOUDINARY_URL
          ? "true"
          : "false";

      const mediaProvider =
        cleanEnv.USE_CLOUDINARY === "true"
          ? "Cloudinary"
          : "Backblaze B2";

      console.log(
        "Starting Controlled Motives Django container"
      );

      console.log("Media provider:", mediaProvider);

      console.log(
        "B2 configuration present:",
        Boolean(
          cleanEnv.AWS_ACCESS_KEY_ID &&
          cleanEnv.AWS_SECRET_ACCESS_KEY &&
          cleanEnv.AWS_STORAGE_BUCKET_NAME
        )
      );

      console.log(
        "Cloudinary configuration present:",
        Boolean(cleanEnv.CLOUDINARY_URL)
      );

      console.log("Django environment: production");
      console.log("Container HTTP port:", CONTAINER_PORT);


      container.start({
        image: container.images.base,
        instance: "basic",
        enableInternet: true,
        env: cleanEnv,
      });

      console.log(
        "Controlled Motives container start requested"
      );
    }

    this.observeExit();

    await container.setInactivityTimeout(IDLE_TIMEOUT);

    const port = container.getTcpPort(CONTAINER_PORT);

    let lastError;

    console.log(
      "Waiting for Django HTTP server on port",
      CONTAINER_PORT
    );

    for (
      let attempt = 1;
      attempt <= STARTUP_ATTEMPTS;
      attempt++
    ) {
      try {
        const response = await port.fetch(
          "http://container/",
          {
            signal: AbortSignal.timeout(
              STARTUP_REQUEST_TIMEOUT
            ),
            redirect: "manual",
          }
        );

        const status = response.status;

        await response.body?.cancel();

        console.log(
          "Django HTTP server reachable:",
          status,
          "Attempt:",
          attempt
        );

        return;
      } catch (error) {
        lastError = error;

        if (
          attempt === 1 ||
          attempt % 10 === 0
        ) {
          console.warn(
            "Django startup probe failed:",
            {
              attempt,
              maxAttempts: STARTUP_ATTEMPTS,
              containerRunning: container.running,
              error: error?.message || String(error),
            }
          );
        }

        await scheduler.wait(STARTUP_RETRY_DELAY);
      }
    }

    console.error(
      "Django container readiness failure:",
      {
        containerRunning: container.running,
        port: CONTAINER_PORT,
        attempts: STARTUP_ATTEMPTS,
        lastError: lastError?.message || String(lastError),
      }
    );

    throw new Error(
      `Django container did not become ready on port ${CONTAINER_PORT}`,
      { cause: lastError }
    );
  }

  // ───────────────────────────────────────────────────────────
  // CONTAINER LIFECYCLE MONITORING
  // ───────────────────────────────────────────────────────────

  observeExit() {
    if (this.monitoring) {
      return;
    }

    const container = this.ctx.container;

    this.monitoring = container
      .monitor()
      .then(() => {
        console.log(
          "Controlled Motives container exited successfully"
        );
      })
      .catch((error) => {
        console.error(
          "CONTROLLED MOTIVES CONTAINER FAILURE:",
          {
            message: error?.message || String(error),
            exitCode: error?.exitCode,
            stack: error?.stack,
          }
        );
      })
      .finally(() => {
        this.monitoring = undefined;
      });

    this.ctx.waitUntil(this.monitoring);
  }
}

// ─────────────────────────────────────────────────────────────
// WORKER ENTRY POINT
// ─────────────────────────────────────────────────────────────

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";

    // API domain: forward all API requests to Django.
    if (url.hostname === "api.controlledmotives.com") {
      if (request.method === "OPTIONS") {
        return preflightResponse(request);
      }

      try {
        const id = env.BACKEND.idFromName(
          "controlledmotives-main"
        );

        const backend = env.BACKEND.get(id);

        const response = await backend.fetch(request);

        return addCors(response, origin);
      } catch (error) {
        console.error(
          "Controlled Motives Worker request failed:",
          {
            message: error?.message || String(error),
            cause: error?.cause?.message,
            stack: error?.stack,
          }
        );

        const headers = corsHeaders(origin);

        headers.set("Content-Type", "application/json");

        return new Response(
          JSON.stringify({
            error: "Backend temporarily unavailable",
          }),
          {
            status: 502,
            headers,
          }
        );
      }
    }

    // Main website: serve Vite's built frontend.
    if (
      url.hostname === "controlledmotives.com" ||
      url.hostname === "www.controlledmotives.com"
    ) {
      return env.ASSETS.fetch(request);
    }

    return new Response("Not found", {
      status: 404,
    });
  },
};
