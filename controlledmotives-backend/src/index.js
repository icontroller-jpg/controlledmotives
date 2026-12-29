
import { DurableObject } from "cloudflare:workers";

const IDLE_TIMEOUT = 5 * 60 * 1000;

export class Backend extends DurableObject {
  starting;

  async fetch(request) {
    this.starting ??= this.startContainer().finally(() => {
      this.starting = undefined;
    });

    await this.starting;

    const originalUrl = new URL(request.url);
    const url = new URL(request.url);

    url.protocol = "http:";
    url.hostname = "container";

    const forwarded = new Request(url, request);

    forwarded.headers.delete("host");
    forwarded.headers.set(
      "x-forwarded-proto",
      originalUrl.protocol.slice(0, -1)
    );

    return this.ctx.container.getTcpPort(8000).fetch(forwarded);
  }

  async startContainer() {
    const container = this.ctx.container;

    if (!container.running) {
      if (!this.env.DATABASE_URL) {
        throw new Error("DATABASE_URL Worker secret is missing");
      }

      if (!this.env.SECRET_KEY) {
        throw new Error("SECRET_KEY Worker secret is missing");
      }

      const containerEnv = {
        DATABASE_URL: this.env.DATABASE_URL,
        SECRET_KEY: this.env.SECRET_KEY,
        DEBUG: "False",

        FRONTEND_URL: this.env.FRONTEND_URL,
        API_URL: this.env.API_URL,
        SECURE_SSL_REDIRECT: this.env.SECURE_SSL_REDIRECT,
        NUM_PROXIES: this.env.NUM_PROXIES,

        // Email
        EMAIL_HOST: this.env.EMAIL_HOST,
        EMAIL_PORT: this.env.EMAIL_PORT,
        EMAIL_USE_TLS: this.env.EMAIL_USE_TLS,
        EMAIL_HOST_USER: this.env.EMAIL_HOST_USER,
        EMAIL_HOST_PASSWORD: this.env.EMAIL_HOST_PASSWORD,
        DEFAULT_FROM_EMAIL: this.env.DEFAULT_FROM_EMAIL,

        // Backblaze B2
        AWS_ACCESS_KEY_ID: this.env.AWS_ACCESS_KEY_ID,
        AWS_SECRET_ACCESS_KEY: this.env.AWS_SECRET_ACCESS_KEY,

        // Private advisor desk
        DESK_LINK_KEY: this.env.DESK_LINK_KEY,
        DESK_PRIVATE_ROOT: this.env.DESK_PRIVATE_ROOT,
        DESK_S3_BUCKET: this.env.DESK_S3_BUCKET,

        // Cloudinary
        USE_CLOUDINARY: this.env.USE_CLOUDINARY,

        // Other APIs
        PEXELS_API_KEY: this.env.PEXELS_API_KEY,
        PINATA_JWT: this.env.PINATA_JWT,

        // Wallet and provenance integrations
        PLATFORM_WALLET_PRIVATE_KEY: this.env.PLATFORM_WALLET_PRIVATE_KEY,
        PLATFORM_WALLET_ADDRESS: this.env.PLATFORM_WALLET_ADDRESS,
        INFURA_WSS_URL: this.env.INFURA_WSS_URL,
        TOKEN_CONTRACT_ADDRESS: this.env.TOKEN_CONTRACT_ADDRESS,
        NFT_CONTRACT_ADDRESS: this.env.NFT_CONTRACT_ADDRESS,
        ETHEREUM_RPC_URL: this.env.ETHEREUM_RPC_URL,

        // Paynow
        PAYNOW_INTEGRATION_ID: this.env.PAYNOW_INTEGRATION_ID,
        PAYNOW_INTEGRATION_KEY: this.env.PAYNOW_INTEGRATION_KEY,
        PAYNOW_MERCHANT_LOGIN_EMAIL: this.env.PAYNOW_MERCHANT_LOGIN_EMAIL,

        // PlusPesa
        PLUSPESA_BASE_URL: this.env.PLUSPESA_BASE_URL,
        PLUSPESA_PUBLIC_KEY: this.env.PLUSPESA_PUBLIC_KEY,
        PLUSPESA_SECRET_KEY: this.env.PLUSPESA_SECRET_KEY,
        PLUSPESA_CALLBACK_SECRET: this.env.PLUSPESA_CALLBACK_SECRET,
        PLUSPESA_USD_TZS_RATE: this.env.PLUSPESA_USD_TZS_RATE,
        PLUSPESA_PROMPT_TTL_SECONDS: this.env.PLUSPESA_PROMPT_TTL_SECONDS,

        // Binance Pay
        BINANCE_PAY_ENABLED: this.env.BINANCE_PAY_ENABLED,
        BINANCE_PAY_API_KEY: this.env.BINANCE_PAY_API_KEY,
        BINANCE_PAY_SECRET_KEY: this.env.BINANCE_PAY_SECRET_KEY,
        BINANCE_API_KEY: this.env.BINANCE_API_KEY,
        BINANCE_API_SECRET: this.env.BINANCE_API_SECRET,

        // Razorpay
        RAZORPAY_KEY_ID: this.env.RAZORPAY_KEY_ID,
        RAZORPAY_KEY_SECRET: this.env.RAZORPAY_KEY_SECRET,
        RAZORPAYX_ACCOUNT_NUMBER: this.env.RAZORPAYX_ACCOUNT_NUMBER,
        RAZORPAYX_WEBHOOK_SECRET: this.env.RAZORPAYX_WEBHOOK_SECRET,

        // Other payments and services
        RESEND_API_KEY: this.env.RESEND_API_KEY,
        MOONPAY_API_KEY: this.env.MOONPAY_API_KEY,
        MOONPAY_SECRET_KEY: this.env.MOONPAY_SECRET_KEY,
        MOONPAY_WEBHOOK_KEY: this.env.MOONPAY_WEBHOOK_KEY,
        STRIPE_SECRET_KEY: this.env.STRIPE_SECRET_KEY,

        // Administration
        ADMIN_URL: this.env.ADMIN_URL,
      };

      // Do not pass undefined values into the container.
      const cleanEnv = Object.fromEntries(
        Object.entries(containerEnv).filter(
          ([, value]) => value !== undefined
        )
      );

      container.start({
        image: container.images.base,
        instance: "basic",
        enableInternet: true,
        env: cleanEnv,
      });
    }

    await container.setInactivityTimeout(IDLE_TIMEOUT);

    const port = container.getTcpPort(8000);
    let lastError;

    for (let attempt = 0; attempt < 100; attempt++) {
      try {
        const response = await port.fetch("http://container/", {
          signal: AbortSignal.timeout(1000),
        });

        await response.body?.cancel();

        if (response.ok) {
          return;
        }

        throw new Error(`Django returned ${response.status}`);
      } catch (error) {
        lastError = error;
        await scheduler.wait(200);
      }
    }

    throw new Error("Django container did not become ready", {
      cause: lastError,
    });
  }
}

export default {
  async fetch(request, env) {
    const id = env.BACKEND.idFromName("controlledmotives-main");
    const backend = env.BACKEND.get(id);

    return backend.fetch(request);
  },
};
