
import React, { useState } from "react";
import axios from "axios";
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { router } from "expo-router";
import api from "../services/api";

interface Source {
  original_filename?: string;
  filename?: string;
  document_id?: number;
  page_number?: number;
  chunk_id?: number;
  score?: number;
}

function getQuestionErrorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return "Unable to get an answer. Please try again.";
  }

  const detail = error.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg)
      .filter((message): message is string => typeof message === "string");
    if (messages.length) return messages.join(" ");
  }

  if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") {
    return "Searching your records is taking longer than expected. Please try again shortly.";
  }
  if (!error.response) {
    return "Could not reach the Healthcare AI server. Check your connection and try again.";
  }

  return "The AI assistant could not process your question. Please try again shortly.";
}

export default function AIAssistant() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(false);
  const [hasAsked, setHasAsked] = useState(false);
  const [sufficientEvidence, setSufficientEvidence] = useState(true);

  const askQuestion = async () => {
    const trimmedQuestion = question.trim();

    if (!trimmedQuestion) {
      Alert.alert("Question required", "Please enter your medical question.");
      return;
    }

    try {
      setLoading(true);
      setHasAsked(false);
      setAnswer("");
      setSources([]);

      const response = await api.post(
        "/qa/graph-ask",
        { question: trimmedQuestion },
        { timeout: 480000 }
      );

      const data = response.data;

      const returnedAnswer = data?.answer ?? data?.response;
      setAnswer(
        typeof returnedAnswer === "string" && returnedAnswer.trim()
          ? returnedAnswer
          : "No answer was returned by the AI assistant."
      );

      setSources(Array.isArray(data?.sources) ? data.sources : []);
      setSufficientEvidence(data?.sufficient_evidence !== false);
      setHasAsked(true);
    } catch (error: unknown) {
      const message = getQuestionErrorMessage(error);
      console.error("Medical QA error:", axios.isAxiosError(error)
        ? { code: error.code, status: error.response?.status, detail: error.response?.data?.detail }
        : error);
      Alert.alert("AI Assistant Error", message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()}>
          <Text style={styles.backText}>← Back to Dashboard</Text>
        </TouchableOpacity>

        <Text style={styles.headerTitle}>AI Medical Assistant</Text>
        <Text style={styles.subtitle}>
          Ask questions about your uploaded medical records
        </Text>
      </View>

      <ScrollView
        style={styles.content}
        contentContainerStyle={styles.contentContainer}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.infoCard}>
          <Text style={styles.aiIcon}>✦</Text>
          <Text style={styles.infoTitle}>Your Medical AI Assistant</Text>
          <Text style={styles.infoText}>
            Ask questions about your medical reports, test results,
            prescriptions and medical history.
          </Text>
        </View>

        <Text style={styles.sectionTitle}>Ask a Medical Question</Text>

        <TextInput
          style={styles.input}
          placeholder="Example: What is my HbA1c result?"
          placeholderTextColor="#9292A3"
          value={question}
          onChangeText={setQuestion}
          multiline
          maxLength={2000}
          editable={!loading}
        />

        <TouchableOpacity
          style={[styles.askButton, loading && styles.disabledButton]}
          onPress={askQuestion}
          disabled={loading}
        >
          {loading ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.askButtonText}>✦ Ask AI Assistant</Text>
          )}
        </TouchableOpacity>

        {loading && (
          <Text style={styles.loadingText}>
            Searching your medical records and preparing an answer...
          </Text>
        )}

        {hasAsked && (
          <View style={styles.answerCard}>
            <Text style={styles.sectionTitle}>AI Response</Text>

            {!sufficientEvidence && (
              <View style={styles.warningBox}>
                <Text style={styles.warningText}>
                  Not enough relevant information was found in your uploaded
                  records to answer this question reliably.
                </Text>
              </View>
            )}

            <Text style={styles.answerText}>{answer}</Text>

            <Text style={styles.sourceHeading}>
              Supporting Medical Sources
            </Text>

            {sources.length > 0 ? (
              sources.map((source, index) => (
                <View
                  key={`${source.document_id ?? "doc"}-${source.chunk_id ?? index}-${index}`}
                  style={styles.sourceCard}
                >
                  <Text style={styles.sourceTitle}>
                    📄 {source.original_filename ||
                      source.filename ||
                      `Medical Document ${index + 1}`}
                  </Text>

                  {source.page_number !== undefined && (
                    <Text style={styles.sourceDetail}>
                      Page: {source.page_number}
                    </Text>
                  )}

                  {source.document_id !== undefined && (
                    <Text style={styles.sourceDetail}>
                      Document ID: {source.document_id}
                    </Text>
                  )}
                </View>
              ))
            ) : (
              <Text style={styles.noSourceText}>
                No supporting document references were returned.
              </Text>
            )}

            <Text style={styles.disclaimer}>
              This AI assistant provides information from available medical
              records and does not replace professional medical advice.
            </Text>
          </View>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#F5F6FC",
  },
  header: {
    backgroundColor: "#FFFFFF",
    paddingHorizontal: 22,
    paddingTop: Platform.OS === "android" ? 40 : 55,
    paddingBottom: 22,
  },
  backText: {
    color: "#6658D8",
    fontSize: 16,
    fontWeight: "600",
    marginBottom: 18,
  },
  headerTitle: {
    fontSize: 25,
    fontWeight: "bold",
    color: "#24243A",
  },
  subtitle: {
    fontSize: 14,
    color: "#77778A",
    marginTop: 7,
  },
  content: {
    flex: 1,
  },
  contentContainer: {
    padding: 20,
    paddingBottom: 40,
  },
  infoCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 20,
    marginBottom: 25,
    alignItems: "center",
  },
  aiIcon: {
    fontSize: 34,
    color: "#6658D8",
    marginBottom: 8,
  },
  infoTitle: {
    fontSize: 18,
    fontWeight: "bold",
    color: "#292940",
    marginBottom: 8,
  },
  infoText: {
    fontSize: 14,
    color: "#77778A",
    textAlign: "center",
    lineHeight: 21,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: "bold",
    color: "#292940",
    marginBottom: 13,
  },
  input: {
    minHeight: 110,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E1ED",
    borderRadius: 13,
    padding: 15,
    fontSize: 15,
    color: "#292940",
    textAlignVertical: "top",
  },
  askButton: {
    backgroundColor: "#6658D8",
    padding: 16,
    borderRadius: 12,
    alignItems: "center",
    marginTop: 15,
  },
  disabledButton: {
    opacity: 0.65,
  },
  askButtonText: {
    color: "#FFFFFF",
    fontWeight: "bold",
    fontSize: 16,
  },
  loadingText: {
    color: "#6658D8",
    textAlign: "center",
    marginTop: 15,
  },
  answerCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 15,
    padding: 18,
    marginTop: 25,
    marginBottom: 30,
  },
  answerText: {
    fontSize: 15,
    color: "#37374B",
    lineHeight: 24,
    marginBottom: 20,
  },
  warningBox: {
    backgroundColor: "#FFF4DF",
    padding: 12,
    borderRadius: 9,
    marginBottom: 15,
  },
  warningText: {
    color: "#855A16",
    fontSize: 13,
    lineHeight: 19,
  },
  sourceHeading: {
    fontSize: 16,
    fontWeight: "bold",
    color: "#292940",
    marginBottom: 12,
  },
  sourceCard: {
    backgroundColor: "#F5F4FC",
    padding: 13,
    borderRadius: 10,
    marginBottom: 10,
  },
  sourceTitle: {
    color: "#4D43B5",
    fontWeight: "600",
    fontSize: 14,
  },
  sourceDetail: {
    color: "#77778A",
    fontSize: 13,
    marginTop: 5,
  },
  noSourceText: {
    color: "#77778A",
    fontSize: 13,
  },
  disclaimer: {
    fontSize: 12,
    color: "#88889A",
    lineHeight: 18,
    marginTop: 18,
  },
});
