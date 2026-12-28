# Release blockers

**DRAFT FOR COUNSEL REVIEW**

- Review the [legal decision log](COUNSEL-REVIEW.md#counsel-decision-log) with qualified counsel. Establish jurisdiction list, controller roles, privacy contact, age policy and applicable rights/appeal processes. Approve product claims and public disclosures.
- Verify guest and account web paths and install/run Android debug and an iOS Simulator against a controlled HTTPS backend. Verify physical camera and microphone permissions, permission denial, foreground/background cleanup, offline data after logout/deletion, external navigation and native network traffic.
- Capture real egress with production-format clients and every enabled local model service. Include MediaPipe initialization and inference, Garmin exchange, Stripe sandbox, voice model cache, ComfyUI workflow, redirects and failure paths. Verify that no device frames or pose landmarks leave the app.
- Stage a two-account hosted deletion/export exercise with actual Chroma, files, proxies, model service stores and backup restores. Prove deletion persists after restore. Verify retention jobs and data removal across every host, including failed purges and logs. Implement operational alert escalation and validate historical and offline migrations.
- Define and validate production deployment security, access logging and rate limits, storage encryption, session controls, and third-party dependencies. Each server process now refuses sign-in for an account name for 15 minutes after five failed attempts. Client-based limits and limits shared across processes still need a proxy or shared store. Complete defensive review of permissions and tenant isolation. Rehearse incident response.
- Review Apple/Google privacy declarations, deployment conditions, billing receipts, cancellation and refund flows. Suggested Pro prices are $7.99 monthly and $59.99 annually. Live web billing and native subscriptions stay disabled.
- Provide end-to-end checks for generated guidance and inappropriate injury, allergy, recovery or diagnosis claims. Approve model versions, deployment configuration and supported asset sources before public use.
