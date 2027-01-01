import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import api from "../services/api";

interface MedicalDocument {
  id: number;
  original_filename: string;
  processing_status: string;
  upload_date: string;
  page_count: number;
  chunk_count: number;
}

export default function RecentReports() {
  const router = useRouter();

  const [documents, setDocuments] = useState<MedicalDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadReports = async () => {
    try {
      const response = await api.get("/documents");

      const reports: MedicalDocument[] =
        response.data?.documents || [];

      reports.sort(
        (a, b) =>
          new Date(b.upload_date).getTime() -
          new Date(a.upload_date).getTime()
      );

      setDocuments(reports);
    } catch (error: any) {
      Alert.alert(
        "Error",
        error.response?.data?.detail ||
          "Unable to load recent medical reports."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useFocusEffect(
    useCallback(() => {
      loadReports();
    }, [])
  );

  const formatDate = (date: string) => {
    if (!date) return "Date unavailable";

    const parsedDate = new Date(date);

    if (isNaN(parsedDate.getTime())) {
      return "Date unavailable";
    }

    return parsedDate.toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  };

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case "completed":
        return "#16834A";
      case "failed":
        return "#D14343";
      case "processing":
        return "#D18A16";
      default:
        return "#777777";
    }
  };

  if (loading) {
    return (
      <View style={styles.loader}>
        <ActivityIndicator size="large" color="#6256D9" />
        <Text style={styles.loadingText}>Loading recent reports...</Text>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity
          style={styles.backButton}
          onPress={() => router.back()}
        >
          <Text style={styles.backText}>‹ Back</Text>
        </TouchableOpacity>

        <Text style={styles.heading}>Recent Reports</Text>
        <Text style={styles.subtitle}>
          Your uploaded medical documents
        </Text>
      </View>

      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        <TouchableOpacity
          style={styles.refreshButton}
          onPress={() => {
            setRefreshing(true);
            loadReports();
          }}
        >
          <Text style={styles.refreshText}>
            {refreshing ? "Refreshing..." : "↻ Refresh Reports"}
          </Text>
        </TouchableOpacity>

        {documents.length === 0 ? (
          <View style={styles.emptyCard}>
            <Text style={styles.emptyIcon}>📄</Text>
            <Text style={styles.emptyTitle}>No Reports Available</Text>
            <Text style={styles.emptyText}>
              Your uploaded medical reports will appear here.
            </Text>

            <TouchableOpacity
              style={styles.uploadButton}
              onPress={() => router.push("/upload-documents")}
            >
              <Text style={styles.uploadButtonText}>
                Upload Medical Report
              </Text>
            </TouchableOpacity>
          </View>
        ) : (
          documents.map((document) => (
            <View key={document.id} style={styles.reportCard}>
              <View style={styles.reportTop}>
                <Text style={styles.pdfIcon}>📄</Text>

                <View style={styles.reportInfo}>
                  <Text style={styles.fileName}>
                    {document.original_filename}
                  </Text>

                  <Text style={styles.date}>
                    Uploaded: {formatDate(document.upload_date)}
                  </Text>
                </View>
              </View>

              <View style={styles.divider} />

              <View style={styles.detailsRow}>
                <Text style={styles.detailLabel}>Document ID</Text>
                <Text style={styles.detailValue}>#{document.id}</Text>
              </View>

              <View style={styles.detailsRow}>
                <Text style={styles.detailLabel}>Pages</Text>
                <Text style={styles.detailValue}>
                  {document.page_count ?? 0}
                </Text>
              </View>

              <View style={styles.detailsRow}>
                <Text style={styles.detailLabel}>Text Chunks</Text>
                <Text style={styles.detailValue}>
                  {document.chunk_count ?? 0}
                </Text>
              </View>

              <View style={styles.statusContainer}>
                <Text style={styles.detailLabel}>Processing Status</Text>

                <Text
                  style={[
                    styles.status,
                    {
                      color: getStatusColor(
                        document.processing_status
                      ),
                    },
                  ]}
                >
                  {(document.processing_status || "Pending").toUpperCase()}
                </Text>
              </View>
            </View>
          ))
        )}

        <TouchableOpacity
          style={styles.assistantButton}
          onPress={() => router.push("/ai-assistant")}
        >
          <Text style={styles.assistantButtonText}>
            Ask AI About My Reports
          </Text>
        </TouchableOpacity>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#F5F7FF",
  },
  loader: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: "#F5F7FF",
  },
  loadingText: {
    marginTop: 12,
    color: "#555",
  },
  header: {
    backgroundColor: "#6256D9",
    paddingTop: 55,
    paddingBottom: 25,
    paddingHorizontal: 22,
    borderBottomLeftRadius: 25,
    borderBottomRightRadius: 25,
  },
  backButton: {
    marginBottom: 15,
  },
  backText: {
    color: "#FFFFFF",
    fontSize: 17,
  },
  heading: {
    color: "#FFFFFF",
    fontSize: 25,
    fontWeight: "bold",
  },
  subtitle: {
    color: "#E8E5FF",
    fontSize: 14,
    marginTop: 6,
  },
  content: {
    padding: 18,
    paddingBottom: 35,
  },
  refreshButton: {
    alignSelf: "flex-end",
    paddingVertical: 10,
    paddingHorizontal: 15,
    marginBottom: 12,
  },
  refreshText: {
    color: "#6256D9",
    fontWeight: "600",
  },
  emptyCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 25,
    alignItems: "center",
    marginTop: 15,
  },
  emptyIcon: {
    fontSize: 42,
    marginBottom: 12,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: "bold",
    color: "#292929",
  },
  emptyText: {
    fontSize: 14,
    color: "#777",
    textAlign: "center",
    marginTop: 8,
    lineHeight: 21,
  },
  uploadButton: {
    backgroundColor: "#6256D9",
    paddingVertical: 12,
    paddingHorizontal: 20,
    borderRadius: 9,
    marginTop: 20,
  },
  uploadButtonText: {
    color: "#FFFFFF",
    fontWeight: "bold",
  },
  reportCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    padding: 16,
    marginBottom: 15,
    elevation: 2,
  },
  reportTop: {
    flexDirection: "row",
    alignItems: "center",
  },
  pdfIcon: {
    fontSize: 30,
    marginRight: 12,
  },
  reportInfo: {
    flex: 1,
  },
  fileName: {
    fontSize: 15,
    fontWeight: "bold",
    color: "#292929",
  },
  date: {
    color: "#777",
    fontSize: 12,
    marginTop: 5,
  },
  divider: {
    height: 1,
    backgroundColor: "#EEEEF4",
    marginVertical: 14,
  },
  detailsRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 10,
  },
  detailLabel: {
    fontSize: 13,
    color: "#777",
  },
  detailValue: {
    fontSize: 13,
    color: "#333",
    fontWeight: "600",
  },
  statusContainer: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 3,
  },
  status: {
    fontSize: 12,
    fontWeight: "bold",
  },
  assistantButton: {
    backgroundColor: "#6256D9",
    borderRadius: 10,
    padding: 15,
    alignItems: "center",
    marginTop: 8,
  },
  assistantButtonText: {
    color: "#FFFFFF",
    fontWeight: "bold",
    fontSize: 14,
  },
});