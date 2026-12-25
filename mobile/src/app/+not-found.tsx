/** A link this build does not know (an old one, or one from a newer version) opens the first tab. */
import { Redirect } from "expo-router";

export default function NotFound() {
  return <Redirect href="/" />;
}
