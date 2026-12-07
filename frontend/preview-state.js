/**
 * Pure preview-correlation helpers, independent of the DOM/renderer.
 */

export function previewResponseIsCurrent({
  run,
  currentRun,
  requestEpoch,
  currentRequestEpoch,
  previewToken,
  currentPreviewToken,
  artifactId,
  currentArtifactId,
  artifactSha256,
  currentArtifactSha256,
  signature,
  currentSignature,
  status = "loading",
}) {
  return (
    run === currentRun &&
    requestEpoch === currentRequestEpoch &&
    previewToken === currentPreviewToken &&
    artifactId === currentArtifactId &&
    artifactSha256 === currentArtifactSha256 &&
    signature === currentSignature &&
    status === "loading"
  );
}
