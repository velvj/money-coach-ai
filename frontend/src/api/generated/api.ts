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
export const {
  useSignupMutation,
  useLoginMutation,
  useChangePasswordMutation,
} = injectedRtkApi;
