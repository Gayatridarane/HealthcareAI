import { useCallback, useState } from "react";
import { ActivityIndicator, Alert, ScrollView, StatusBar, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import api from "../../services/api";
import { clearDoctorSession } from "../../services/doctor-auth";

type Patient = { id: number; full_name: string; email: string; phone: string; date_of_birth?: string; gender?: string };
type Document = { id: number; original_filename: string; processing_status: string; upload_date?: string };
type Source = { original_filename: string; document_id: number; page_number: number; chunk_id?: number; snippet?: string };

export default function DoctorPatientScreen() {
  const router = useRouter();
  const { patientId } = useLocalSearchParams<{ patientId: string }>();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<Source[]>([]);

  const loadPatient = useCallback(async () => {
    if (!patientId) return;
    setLoading(true);
    setError("");
    try {
      const [patientResponse, documentsResponse] = await Promise.all([
        api.get(`/doctor/patients/${patientId}`),
        api.get(`/doctor/patients/${patientId}/documents`),
      ]);
      setPatient(patientResponse.data);
      setDocuments(documentsResponse.data?.documents || []);
    } catch (requestError: any) {
      if (requestError.response?.status === 401) {
        await clearDoctorSession();
        router.replace("/");
        return;
      }
      setError(requestError.response?.data?.detail || "Unable to load this patient's shared records.");
    } finally {
      setLoading(false);
    }
  }, [patientId, router]);

  useFocusEffect(useCallback(() => { void loadPatient(); }, [loadPatient]));

  const askQuestion = async () => {
    const trimmed = question.trim();
    if (!trimmed) { Alert.alert("Question required", "Enter a question about the patient's shared records."); return; }
    setAsking(true);
    setAnswer("");
    setSources([]);
    try {
      const response = await api.post("/qa/doctor-graph-ask", { patient_id: Number(patientId), question: trimmed });
      setAnswer(response.data?.answer || "No answer was returned.");
      setSources(Array.isArray(response.data?.sources) ? response.data.sources : []);
    } catch (requestError: any) {
      if (requestError.response?.status === 401) {
        await clearDoctorSession();
        router.replace("/");
        return;
      }
      Alert.alert("AI Assistant Error", requestError.response?.data?.detail || "Unable to answer from this patient's shared records.");
    } finally {
      setAsking(false);
    }
  };

  if (loading) return <SafeAreaView style={styles.centered}><StatusBar barStyle="dark-content" /><ActivityIndicator size="large" color="#6658d8" /><Text style={styles.subtitle}>Loading shared patient record…</Text></SafeAreaView>;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <StatusBar barStyle="dark-content" />
      <ScrollView contentContainerStyle={styles.content}>
        <TouchableOpacity onPress={() => router.back()}><Text style={styles.back}>‹ Authorized patients</Text></TouchableOpacity>
        {error || !patient ? <View style={styles.card}><Text style={styles.title}>Patient record unavailable</Text><Text style={styles.subtitle}>{error || "Patient not found."}</Text><TouchableOpacity onPress={() => void loadPatient()} style={styles.primary}><Text style={styles.primaryText}>Retry</Text></TouchableOpacity></View> : <>
          <Text style={styles.title}>{patient.full_name}</Text>
          <Text style={styles.subtitle}>{patient.email}</Text>
          <View style={styles.card}>
            <Text style={styles.section}>Patient profile</Text>
            <Text style={styles.detail}>Phone: {patient.phone || "Not provided"}</Text>
            <Text style={styles.detail}>Date of birth: {patient.date_of_birth || "Not provided"}</Text>
            <Text style={styles.detail}>Gender: {patient.gender || "Not provided"}</Text>
          </View>
          <Text style={styles.section}>Shared medical documents</Text>
          {documents.length ? documents.map((document) => <TouchableOpacity key={document.id} style={styles.document} onPress={() => router.push({ pathname: "/doctor-document/[patientId]/[documentId]", params: { patientId: String(patient.id), documentId: String(document.id) } })}>
            <Text style={styles.docName}>{document.original_filename}</Text>
            <Text style={styles.subtitle}>{document.processing_status.toUpperCase()} · View extracted pages</Text>
          </TouchableOpacity>) : <View style={styles.empty}><Text style={styles.detail}>No documents have been shared yet.</Text></View>}
          <View style={styles.card}>
            <Text style={styles.section}>Ask about these records</Text>
            <TextInput style={styles.input} placeholder="Ask a question about the shared medical history" placeholderTextColor="#9292A3" multiline value={question} onChangeText={setQuestion} editable={!asking} />
            <TouchableOpacity style={styles.primary} disabled={asking} onPress={askQuestion}>{asking ? <ActivityIndicator color="#fff" /> : <Text style={styles.primaryText}>Ask AI Assistant</Text>}</TouchableOpacity>
            {answer ? <><Text style={styles.answer}>{answer}</Text><Text style={styles.section}>Sources</Text>{sources.length ? sources.map((source, index) => <View key={`${source.document_id}-${source.chunk_id || index}`} style={styles.source}><Text style={styles.sourceTitle}>{source.original_filename}</Text><Text style={styles.subtitle}>Document {source.document_id} · Page {source.page_number}</Text>{source.snippet ? <Text style={styles.detail}>{source.snippet}</Text> : null}</View>) : <Text style={styles.subtitle}>No supporting source was returned.</Text>}</> : null}
          </View>
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f5f6fb" },
  centered: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: "#f5f6fb" },
  content: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 36 },
  back: { color: "#5145bd", fontWeight: "700", fontSize: 14, marginBottom: 18 },
  title: { color: "#25263b", fontSize: 24, fontWeight: "700" },
  subtitle: { color: "#77798b", fontSize: 13, lineHeight: 19, marginTop: 5 },
  card: { backgroundColor: "#fff", borderRadius: 14, padding: 16, marginTop: 17, borderWidth: 1, borderColor: "#e9eaf2" },
  section: { color: "#25263b", fontSize: 16, fontWeight: "700", marginBottom: 9 },
  detail: { color: "#55566a", fontSize: 13, lineHeight: 20, marginTop: 4 },
  document: { backgroundColor: "#fff", borderRadius: 13, padding: 15, marginTop: 9, borderWidth: 1, borderColor: "#e9eaf2" },
  docName: { color: "#292a3e", fontWeight: "700", fontSize: 13 },
  empty: { backgroundColor: "#fff", borderRadius: 13, padding: 17, marginTop: 8 },
  input: { minHeight: 95, textAlignVertical: "top", borderWidth: 1, borderColor: "#e2e1ed", borderRadius: 10, padding: 12, color: "#292a3e", backgroundColor: "#fff" },
  primary: { backgroundColor: "#6658d8", borderRadius: 10, paddingHorizontal: 15, paddingVertical: 12, alignItems: "center", marginTop: 12, alignSelf: "flex-start", minWidth: 130 },
  primaryText: { color: "#fff", fontWeight: "700", fontSize: 13 },
  answer: { color: "#37374b", fontSize: 14, lineHeight: 21, marginTop: 17, marginBottom: 16 },
  source: { backgroundColor: "#f5f4fc", borderRadius: 10, padding: 12, marginTop: 8 },
  sourceTitle: { color: "#4d43b5", fontWeight: "700", fontSize: 13 },
});
