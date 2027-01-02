import { baseApi as api } from "../baseApi";
const injectedRtkApi = api.injectEndpoints({
  endpoints: (build) => ({
    signup: build.mutation<SignupApiResponse, SignupApiArg>({
      query: (queryArg) => ({
        url: `/api/v1/auth/signup`,
        method: "POST",
        body: queryArg.signupIn,
      }),
    }),
    login: build.mutation<LoginApiResponse, LoginApiArg>({
      query: (queryArg) => ({
        url: `/api/v1/auth/login`,
        method: "POST",
        body: queryArg.loginIn,
      }),
    }),
    changePassword: build.mutation<
      ChangePasswordApiResponse,
      ChangePasswordApiArg
    >({
      query: (queryArg) => ({
        url: `/api/v1/auth/password`,
        method: "POST",
        body: queryArg.passwordChangeIn,
      }),
    }),
    createTransaction: build.mutation<
      CreateTransactionApiResponse,
      CreateTransactionApiArg
    >({
      query: (queryArg) => ({
        url: `/api/v1/transactions`,
        method: "POST",
        body: queryArg.transactionIn,
      }),
    }),
    updateTransaction: build.mutation<
      UpdateTransactionApiResponse,
      UpdateTransactionApiArg
    >({
      query: (queryArg) => ({
        url: `/api/v1/transactions/${queryArg.transactionId}`,
        method: "PATCH",
        body: queryArg.transactionPatch,
        headers: {
          "If-Match": queryArg["If-Match"],
        },
      }),
    }),
    deleteTransaction: build.mutation<
      DeleteTransactionApiResponse,
      DeleteTransactionApiArg
    >({
      query: (queryArg) => ({
        url: `/api/v1/transactions/${queryArg.transactionId}`,
        method: "DELETE",
        headers: {
          "If-Match": queryArg["If-Match"],
        },
      }),
    }),
  }),
  overrideExisting: false,
});
export { injectedRtkApi as api };
export type SignupApiResponse = /** status 201 Successful Response */ TokenOut;
export type SignupApiArg = {
  signupIn: SignupIn;
};
export type LoginApiResponse = /** status 200 Successful Response */ TokenOut;
export type LoginApiArg = {
  loginIn: LoginIn;
};
export type ChangePasswordApiResponse = unknown;
export type ChangePasswordApiArg = {
  passwordChangeIn: PasswordChangeIn;
};
export type CreateTransactionApiResponse =
  /** status 201 Successful Response */ TransactionOut;
export type CreateTransactionApiArg = {
  transactionIn: TransactionIn;
};
export type UpdateTransactionApiResponse =
  /** status 200 Successful Response */ TransactionOut;
export type UpdateTransactionApiArg = {
  transactionId: string;
  "If-Match"?: string;
  transactionPatch: TransactionPatch;
};
export type DeleteTransactionApiResponse = unknown;
export type DeleteTransactionApiArg = {
  transactionId: string;
  "If-Match"?: string;
};
export type TokenOut = {
  access_token: string;
  token_type?: "bearer";
  expires_in: number;
};
export type ValidationError = {
  loc: (string | number)[];
  msg: string;
  type: string;
  input?: any;
  ctx?: object;
};
export type HttpValidationError = {
  detail?: ValidationError[];
};
export type SignupIn = {
  email: string;
  password: string;
};
export type LoginIn = {
  email: string;
  password: string;
};
export type PasswordChangeIn = {
  current_password: string;
  new_password: string;
};
export type TransactionOut = {
  id: string;
  txn_date: string;
  description: string;
  merchant_key: string;
  type: "income" | "expense" | "refund" | "savings" | "transfer";
  category_id: string;
  original_amount: string;
  original_currency: string;
  fx_rate: string | null;
  fx_rate_date: string | null;
  base_amount: string | null;
  status: string;
  source: string;
  custom_fields: {
    [key: string]: any;
  };
  row_version: number;
};
export type TransactionIn = {
  type: "income" | "expense" | "refund" | "savings" | "transfer";
  category_id: string;
  txn_date: string;
  original_amount: number | string;
  description?: string;
};
export type TransactionPatch = {
  type?: ("income" | "expense" | "refund" | "savings" | "transfer") | null;
  category_id?: string | null;
  txn_date?: string | null;
  original_amount?: number | string | null;
  description?: string | null;
};
export const {
  useSignupMutation,
  useLoginMutation,
  useChangePasswordMutation,
  useCreateTransactionMutation,
  useUpdateTransactionMutation,
  useDeleteTransactionMutation,
} = injectedRtkApi;
