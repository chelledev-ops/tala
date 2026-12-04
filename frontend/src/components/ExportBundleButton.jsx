import { useState } from "react";
import { Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { downloadBundle } from "@/lib/bundle";

// Exports a package's evidence files, canonical manifest, document digests and
// Stellar reference as one ZIP that can be verified without TALA.
export function ExportBundleButton({ pkg, label = "Export bundle" }) {
  const [busy, setBusy] = useState(false);

  const exportBundle = async () => {
    setBusy(true);
    try {
      const filename = await downloadBundle(pkg);
      toast.success(`Downloaded ${filename}. Run verify.py inside it to check the package offline.`);
    } catch (e) {
      const status = e.response?.status;
      toast.error(
        status === 403
          ? "Your role can't export evidence bundles."
          : `Could not export ${pkg.package_code}.`
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <Button
      data-testid={`export-bundle-${pkg.package_code}`}
      size="sm"
      variant="outline"
      className="text-xs"
      disabled={busy}
      onClick={exportBundle}
      title="Download the evidence files, canonical manifest, SHA-256 digests and Stellar reference"
    >
      <Download className="h-3.5 w-3.5" /> {busy ? "Exporting…" : label}
    </Button>
  );
}
