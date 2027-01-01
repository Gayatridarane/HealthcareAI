
import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import * as DocumentPicker from "expo-document-picker";
import { useRouter } from "expo-router";
import api from "../services/api";

type MedicalDocument = {
  id: number;
  original_filename: string;
  processing_status: string;
  upload_date?: string;
  page_count: number;
  chunk_count: number;
};

export default function UploadDocuments() {
  const router = useRouter();
  const [documents, setDocuments] = useState<MedicalDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);

  const loadDocuments = useCallback(async () => {
    try {
      const response = await api.get("/documents");
      setDocuments(response.data.documents || []);
    } catch (error: any) {
      Alert.alert(
        "Error",
        error.response?.data?.detail || "Unable to load documents."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const uploadDocument = async () => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: "application/pdf",
        copyToCacheDirectory: true,
      });

      if (result.canceled || !result.assets?.length) return;

      const file = result.assets[0];

      if (file.size && file.size > 10 * 1024 * 1024) {
        Alert.alert("File too large", "PDF must be smaller than 10 MB.");
        return;
      }

      setUploading(true);

      const formData = new FormData();
      formData.append("file", {
        uri: file.uri,
        name: file.name,
        type: "application/pdf",
      } as any);

      // Step 1: Upload PDF
      const uploadResponse = await api.post(
        "/documents/upload",
        formData,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        }
      );

      const documentId = uploadResponse.data?.document?.id;

      if (!documentId) {
        await loadDocuments();
        Alert.alert(
          "Uploaded",
          "PDF uploaded, but the document ID was not returned. Extraction was not started."
        );
        return;
      }

      // Step 2: Extract PDF pages and text
      try {
        const extractionResponse = await api.post(
          `/documents/${documentId}/extract`
        );
        const processingStatus = extractionResponse.data?.processing_status;

        await loadDocuments();

        const statusMessage =
          processingStatus === "completed"
            ? "Medical PDF uploaded, extracted, and indexed successfully."
            : processingStatus === "partial"
              ? "PDF text was extracted with warnings. Some pages or search embeddings may need attention."
              : processingStatus === "extracted"
                ? "PDF text was extracted, but search indexing is not complete yet."
                : `PDF upload and extraction finished with status: ${processingStatus || "unknown"}.`; 

        Alert.alert(
          processingStatus === "completed" ? "Success" : "Processing update",
          statusMessage
        );
      } catch (extractionError: any) {
        await loadDocuments();

        Alert.alert(
          "Upload Successful",
          "Your PDF was uploaded, but text extraction could not be completed.\n\n" +
            (extractionError.response?.data?.detail ||
              "Please check the backend logs and try again.")
        );
      }
    } catch (error: any) {
      Alert.alert(
        "Upload failed",
        error.response?.data?.detail || "Unable to upload PDF."
      );
    } finally {
      setUploading(false);
    }
  };

  const deleteDocument = (id: number) => {
    Alert.alert(
      "Delete document",
      "Are you sure you want to delete this PDF?",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Delete",
          style: "destructive",
          onPress: async () => {
            try {
              await api.delete(`/documents/${id}`);
              await loadDocuments();
              Alert.alert("Deleted", "Document deleted successfully.");
            } catch (error: any) {
              Alert.alert(
                "Error",
                error.response?.data?.detail ||
                  "Unable to delete document."
              );
            }
          },
        },
      ]
    );
  };

  const renderDocument = ({ item }: { item: MedicalDocument }) => (
    <View style={styles.documentCard}>
      <Text style={styles.pdfIcon}>📄</Text>

      <View style={styles.documentInfo}>
        <Text style={styles.fileName}>{item.original_filename}</Text>

        <Text style={styles.status}>
          Status: {item.processing_status}
        </Text>

        <Text style={styles.details}>
          Pages: {item.page_count ?? 0} | Chunks: {item.chunk_count ?? 0}
        </Text>
      </View>

      <TouchableOpacity
        onPress={() => deleteDocument(item.id)}
        style={styles.deleteButton}
      >
        <Text style={styles.deleteText}>Delete</Text>
      </TouchableOpacity>
    </View>
  );

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()}>
          <Text style={styles.back}>← Back</Text>
        </TouchableOpacity>

        <Text style={styles.heading}>Medical Documents</Text>

        <Text style={styles.subtitle}>
          Upload and manage your medical PDFs securely.
        </Text>
      </View>

      <TouchableOpacity
        style={[
          styles.uploadButton,
          uploading && styles.uploadButtonDisabled,
        ]}
        onPress={uploadDocument}
        disabled={uploading}
      >
        {uploading ? (
          <View style={styles.uploadingContent}>
            <ActivityIndicator color="#FFFFFF" />
            <Text style={styles.uploadText}>
              Uploading and extracting...
            </Text>
          </View>
        ) : (
          <Text style={styles.uploadText}>＋ Upload Medical PDF</Text>
        )}
      </TouchableOpacity>

      <View style={styles.listHeader}>
        <Text style={styles.sectionTitle}>Uploaded Documents</Text>

        <TouchableOpacity onPress={loadDocuments}>
          <Text style={styles.refresh}>Refresh</Text>
        </TouchableOpacity>
      </View>

      {loading ? (
        <ActivityIndicator size="large" color="#6256D9" />
      ) : (
        <FlatList
          data={documents}
          keyExtractor={(item) => String(item.id)}
          renderItem={renderDocument}
          contentContainerStyle={styles.list}
          ListEmptyComponent={
            <Text style={styles.empty}>
              No medical documents uploaded yet.
            </Text>
          }
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#F5F7FF",
    padding: 20,
  },
  header: {
    marginBottom: 25,
  },
  back: {
    color: "#6256D9",
    fontWeight: "bold",
    marginBottom: 20,
  },
  heading: {
    fontSize: 23,
    fontWeight: "bold",
    color: "#25254A",
  },
  subtitle: {
    color: "#77778A",
    marginTop: 7,
  },
  uploadButton: {
    backgroundColor: "#6256D9",
    padding: 17,
    borderRadius: 12,
    alignItems: "center",
    marginBottom: 25,
  },
  uploadButtonDisabled: {
    opacity: 0.75,
  },
  uploadingContent: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  uploadText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "bold",
  },
  listHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 15,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: "bold",
    color: "#25254A",
  },
  refresh: {
    color: "#6256D9",
    fontWeight: "bold",
  },
  list: {
    paddingBottom: 30,
  },
  documentCard: {
    backgroundColor: "#FFFFFF",
    padding: 15,
    borderRadius: 13,
    marginBottom: 12,
    flexDirection: "row",
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#EEEEF5",
  },
  pdfIcon: {
    fontSize: 27,
    marginRight: 12,
  },
  documentInfo: {
    flex: 1,
  },
  fileName: {
    fontSize: 14,
    fontWeight: "bold",
    color: "#25254A",
  },
  status: {
    fontSize: 12,
    color: "#6256D9",
    marginTop: 5,
  },
  details: {
    fontSize: 12,
    color: "#77778A",
    marginTop: 4,
  },
  deleteButton: {
    padding: 7,
  },
  deleteText: {
    color: "#D14343",
    fontWeight: "bold",
  },
  empty: {
    textAlign: "center",
    color: "#77778A",
    marginTop: 40,
  },
});
