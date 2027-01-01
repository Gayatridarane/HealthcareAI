
import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
  Alert,
} from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import api from "../services/api";

interface MedicalHistoryDetail {
  text: string;
  page_numbers: number[];
}

interface MedicalHistoryDocument {
  document_id: number;
  filename: string;
  details: MedicalHistoryDetail[];
  empty_page_numbers: number[];
}

interface DocumentPageResponse {
  page_number: number;
  extracted_text: string;
}

function consolidateDocumentHistory(
  documentId: number,
  filename: string,
  pages: DocumentPageResponse[]
): MedicalHistoryDocument {
  const detailsByText = new Map<string, MedicalHistoryDetail>();
  const emptyPageNumbers: number[] = [];

  for (const page of [...pages].sort((a, b) => a.page_number - b.page_number)) {
    const lines = (page.extracted_text || "")
      .split(/\r?\n+/)
      .map((line) => line.trim().replace(/\s+/g, " "))
      .filter(Boolean);

    if (lines.length === 0) {
      emptyPageNumbers.push(page.page_number);
      continue;
    }

    for (const line of lines) {
      const key = line.toLocaleLowerCase();
      const existing = detailsByText.get(key);
      if (existing) {
        if (!existing.page_numbers.includes(page.page_number)) {
          existing.page_numbers.push(page.page_number);
        }
      } else {
        detailsByText.set(key, {
          text: line,
          page_numbers: [page.page_number],
        });
      }
    }
  }

  return {
    document_id: documentId,
    filename,
    details: [...detailsByText.values()],
    empty_page_numbers: emptyPageNumbers,
  };
}

export default function MedicalHistory() {
  const router = useRouter();
  const [records, setRecords] = useState<MedicalHistoryDocument[]>([]);
  const [loading, setLoading] = useState(true);

  const loadHistory = useCallback(async () => {
    try {
      setLoading(true);

      const response = await api.get("/documents");
      const documents = response.data.documents || [];

      const processableDocuments = new Map<number, any>();
      for (const doc of documents) {
        if (["completed", "partial", "extracted"].includes(
          String(doc.processing_status || "").toLowerCase()
        )) {
          processableDocuments.set(doc.id, doc);
        }
      }

      const results = await Promise.all(
        [...processableDocuments.values()].map(async (doc: any) => {
          const pagesResponse = await api.get(
            `/documents/${doc.id}/pages`
          );

          return consolidateDocumentHistory(
            doc.id,
            doc.original_filename,
            pagesResponse.data.pages || []
          );
        })
      );

      setRecords(results);
    } catch (error: any) {
      Alert.alert(
        "Error",
        error.response?.data?.detail || "Unable to load medical history."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadHistory();
    }, [loadHistory])
  );

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()}>
          <Text style={styles.back}>← Back</Text>
        </TouchableOpacity>
        <Text style={styles.heading}>Medical History</Text>
        <Text style={styles.subtitle}>
          Information extracted from your uploaded medical records.
        </Text>
      </View>

      {loading ? (
        <ActivityIndicator
          size="large"
          color="#6256D9"
          style={{ marginTop: 40 }}
        />
      ) : (
        <ScrollView contentContainerStyle={styles.content}>
          {records.length === 0 ? (
            <View style={styles.emptyCard}>
              <Text style={styles.emptyIcon}>🩺</Text>
              <Text style={styles.emptyTitle}>No Medical History Available</Text>
              <Text style={styles.emptyText}>
                Upload and process your medical PDFs to view extracted
                medical information here.
              </Text>
              <TouchableOpacity
                style={styles.button}
                onPress={() => router.push("/upload-documents")}
              >
                <Text style={styles.buttonText}>Upload Medical PDF</Text>
              </TouchableOpacity>
            </View>
          ) : (
            records.map((record) => (
              <View
                key={record.document_id}
                style={styles.card}
              >
                <Text style={styles.filename}>📄 {record.filename}</Text>
                <Text style={styles.page}>Document ID: {record.document_id}</Text>
                {record.details.map((detail) => (
                  <View
                    key={`${detail.page_numbers.join(",")}-${detail.text}`}
                    style={styles.detailBlock}
                  >
                    <Text style={styles.page}>
                      Source page{detail.page_numbers.length === 1 ? "" : "s"}: {detail.page_numbers.join(", ")}
                    </Text>
                    <Text style={styles.extractedText}>{detail.text}</Text>
                  </View>
                ))}
                {record.empty_page_numbers.map((pageNumber) => (
                  <View key={`empty-page-${pageNumber}`} style={styles.detailBlock}>
                    <Text style={styles.page}>Source page: {pageNumber}</Text>
                    <Text style={styles.extractedText}>
                      No readable text was extracted from this page.
                    </Text>
                  </View>
                ))}
                {record.details.length === 0 && record.empty_page_numbers.length === 0 ? (
                  <Text style={styles.extractedText}>
                    No readable page text is available for this document.
                  </Text>
                ) : null}
              </View>
            ))
          )}
        </ScrollView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#F5F7FF" },
  header: {
    backgroundColor: "#FFFFFF",
    padding: 20,
    paddingTop: 45,
  },
  back: { color: "#6256D9", fontWeight: "bold", marginBottom: 18 },
  heading: { fontSize: 24, fontWeight: "bold", color: "#25254A" },
  subtitle: { color: "#77778A", marginTop: 7, lineHeight: 20 },
  content: { padding: 18, paddingBottom: 40 },
  card: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    padding: 17,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#EEEEF5",
  },
  filename: { fontSize: 15, fontWeight: "bold", color: "#393078" },
  page: { fontSize: 12, color: "#77778A", marginTop: 8 },
  extractedText: {
    fontSize: 14,
    color: "#37374B",
    lineHeight: 23,
    marginTop: 14,
  },
  detailBlock: {
    borderTopWidth: 1,
    borderTopColor: "#EEEEF5",
    marginTop: 13,
    paddingTop: 1,
  },
  emptyCard: {
    backgroundColor: "#FFFFFF",
    padding: 25,
    borderRadius: 15,
    alignItems: "center",
    marginTop: 30,
  },
  emptyIcon: { fontSize: 40, marginBottom: 12 },
  emptyTitle: { fontSize: 17, fontWeight: "bold", color: "#25254A" },
  emptyText: {
    textAlign: "center",
    color: "#77778A",
    marginTop: 10,
    lineHeight: 21,
  },
  button: {
    backgroundColor: "#6256D9",
    padding: 14,
    borderRadius: 10,
    marginTop: 20,
  },
  buttonText: { color: "#FFFFFF", fontWeight: "bold" },
});
