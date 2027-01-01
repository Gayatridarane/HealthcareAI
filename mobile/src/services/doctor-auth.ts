import * as SecureStore from "expo-secure-store";

export async function clearDoctorSession(): Promise<void> {
  await Promise.all([
    SecureStore.deleteItemAsync("access_token"),
    SecureStore.deleteItemAsync("user_role"),
    SecureStore.deleteItemAsync("user_name"),
    SecureStore.deleteItemAsync("doctor_profile"),
    SecureStore.deleteItemAsync("patient_profile"),
  ]);
}
