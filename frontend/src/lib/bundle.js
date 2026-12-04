import api from "@/lib/api";

// Download a package's portable evidence bundle (a ZIP) through the
// authenticated API and save it with the name the server gives it.
export async function downloadBundle(pkg) {
  const res = await api.get(`/packages/${pkg.id}/bundle`, { responseType: "blob" });
  const disposition = res.headers["content-disposition"] || "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : `tala-bundle-${pkg.package_code || pkg.id}.zip`;

  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
  return filename;
}

// Staff roles the API lets export bundles (GET /api/packages/{id}/bundle).
export const BUNDLE_ROLES = ["LGU Administrator", "LGU Reviewer", "Auditor"];

export const canExportBundle = (user) => Boolean(user && BUNDLE_ROLES.includes(user.role));
