/** Remember UI choices and analysis results in this tab. Never store model credentials. */
import {useEffect, useState} from "react";

export default function useWorkspaceState(key, initial) {
  const name = "meridian.ui." + key;
  const [value, setValue] = useState(() => {
    try {
      const item = sessionStorage.getItem(name);
      if (item !== null) return JSON.parse(item);
    } catch { /* Use defaults for inaccessible or malformed entries. */ }
    return initial;
  });
  useEffect(() => {
    try { sessionStorage.setItem(name, JSON.stringify(value)); }
    catch { /* Large chart results stay available in React memory. */ }
  }, [name, value]);
  return [value, setValue];
}
