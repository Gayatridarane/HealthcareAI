import { useCallback, useState } from "react";
import { ActivityIndicator, ScrollView, StatusBar, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import api from "../../../services/api";
import { clearDoctorSession } from "../../../services/doctor-auth";

type Page = { page_number: number; extracted_text: string };
type DocumentPages = { original_filename: string; processing_status: string; total_pages: number; pages: Page[] };

export default function DoctorDocumentScreen() {
  const router = useRouter();
  const { patientId, documentId } = useLocalSearchParams<{ patientId: string; documentId: string }>();
  const [document, setDocument] = useState<DocumentPages | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadPages = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get(`/doctor/patients/${patientId}/documents/${documentId}/pages`);
      setDocument(response.data);
    } catch (requestError: any) {
      if (requestError.response?.status === 401) {
        await clearDoctorSession();
        router.replace("/");
        return;
      }
      setError(requestError.response?.data?.detail || "Unable to load extracted pages.");
    } finally {
      setLoading(false);
    }
  }, [patientId, documentId, router]);

  useFocusEffect(useCallback(() => { void loadPages(); }, [loadPages]));

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <StatusBar barStyle="dark-content" />
      <ScrollView contentContainerStyle={styles.content}>
        <TouchableOpacity onPress={() => router.back()}><Text style={styles.back}>‹ Patient record</Text></TouchableOpacity>
        {loading ? <View style={styles.centered}><ActivityIndicator size="large" color="#6658d8" /><Text style={styles.subtitle}>Loading document pages…</Text></View> : error ? <View style={styles.card}><Text style={styles.title}>Document unavailable</Text><Text style={styles.subtitle}>{error}</Text><TouchableOpacity style={styles.button} onPress={() => void loadPages()}><Text style={styles.buttonText}>Retry</Text></TouchableOpacity></View> : document ? <>
          <Text style={styles.title}>{document.original_filename}</Text>
          <Text style={styles.subtitle}>Document {documentId} · {document.total_pages} {document.total_pages === 1 ? "page" : "pages"} · {document.processing_status}</Text>
          {document.pages.length ? document.pages.map((page) => <View key={page.page_number} style={styles.card}><Text style={styles.pageTitle}>Page {page.page_number}</Text><Text style={styles.pageText}>{page.extracted_text.trim() || "No extracted text on this page."}</Text></View>) : <View style={styles.card}><Text style={styles.subtitle}>No extracted page content is available.</Text></View>}
        </> : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f5f6fb" },
  content: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 36 },
  back: { color: "#5145bd", fontWeight: "700", fontSize: 14, marginBottom: 18 },
  title: { color: "#25263b", fontSize: 21, fontWeight: "700" },
  subtitle: { color: "#77798b", fontSize: 13, lineHeight: 19, marginTop: 5 },
  card: { backgroundColor: "#fff", borderRadius: 13, padding: 15, marginTop: 12, borderWidth: 1, borderColor: "#e9eaf2" },
  pageTitle: { color: "#5145bd", fontSize: 14, fontWeight: "700", marginBottom: 8 },
  pageText: { color: "#38394d", fontSize: 13, lineHeight: 20 },
  centered: { alignItems: "center", padding: 30 },
  button: { backgroundColor: "#6658d8", paddingHorizontal: 14, paddingVertical: 10, borderRadius: 9, alignSelf: "flex-start", marginTop: 12 },
  buttonText: { color: "#fff", fontSize: 12, fontWeight: "700" },
});
