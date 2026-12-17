#!/usr/bin/env python3
"""Generate a MINIMAL Darwin Libc C-header shim for OFFLINE libc++ cross-compile
capability testing only.

Why this exists
---------------
The 07:59 handover concluded that Debian's libc++ headers "cannot be used for
arm64-apple-ios cross compilation" and that the only options are a full Darwin
C shim or a real iOS SDK. That was a false dichotomy: the project tree already
contains 1,070 REAL XNU exported headers (EXPORT_HDRS) including Darwin-private
headers such as sys/_types/_mbstate_t.h. What libc++ actually needs from the C
library is a small, enumerable set of headers pulled in via #include_next.

This generator writes ONLY the missing C-library declarations. Every header
declares ABI-shaped types and function prototypes; nothing is implemented.
Undefined symbols stay undefined and are left to the guest dyld, exactly like
the existing ios-stubs. clang's own resource headers (stdint.h, stddef.h,
stdarg.h, float.h, limits.h, stdbool.h, stdatomic.h, inttypes.h, tgmath.h)
are NOT duplicated here - #include_next falls through to the clang resource dir.

BOUNDARY (must not be misread)
-----------------------------
These are ABI approximations, NOT an iOS SDK. Compiling successfully here does
NOT mean the output is loadable or runnable on iPadOS. No project source file
is modified. No QEMU, no kernel, no ESP/Data changes, no UI mockups.
"""
import argparse
from pathlib import Path

F = {}

F['prefix.h'] = r'''/* Force-included minimal libc declarations. */
#ifndef QM_DSHIM_PREFIX_H
#define QM_DSHIM_PREFIX_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int strcmp(const char *, const char *);
int strncmp(const char *, const char *, size_t);
size_t strlcpy(char *, const char *, size_t);
int setenv(const char *, const char *, int);
const char *getprogname(void);
int getpid(void);
unsigned int sleep(unsigned int);
void *memset(void *, int, size_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sys/_types/_mbstate_t.h'] = r'''/* Darwin-shaped mbstate_t. The real XNU header derives it from
   __darwin_mbstate_t in <machine/types.h>; here it is declared directly. */
#ifndef QM_DSHIM_MBSTATE_T_H
#define QM_DSHIM_MBSTATE_T_H
typedef struct {
    long long __mbstateL;
    double __mbstateD;
} __darwin_mbstate_t;
typedef __darwin_mbstate_t mbstate_t;
#endif
'''

F['errno.h'] = r'''#ifndef QM_DSHIM_ERRNO_H
#define QM_DSHIM_ERRNO_H
#ifdef __cplusplus
extern "C" {
#endif
extern int errno;
#ifdef __cplusplus
}
#endif
#define EPERM 1
#define ENOENT 2
#define ESRCH 3
#define EINTR 4
#define EIO 5
#define ENXIO 6
#define E2BIG 7
#define ENOEXEC 8
#define EBADF 9
#define ECHILD 10
#define EAGAIN 35
#define ENOMEM 12
#define EACCES 13
#define EFAULT 14
#define EBUSY 16
#define EEXIST 17
#define ENODEV 19
#define EINVAL 22
#define ENFILE 23
#define EMFILE 24
#define ENOSPC 28
#define EPIPE 32
#define EDOM 33
#define ERANGE 34
#define EDEADLK 11
#define ENAMETOOLONG 63
#define ENOSYS 78
#define ELOOP 62
#define EOVERFLOW 84
#define EILSEQ 92
#define ENOTSUP 45
#endif
'''

F['stdlib.h'] = r'''#ifndef QM_DSHIM_STDLIB_H
#define QM_DSHIM_STDLIB_H
#include <stddef.h>
#include <stdint.h>
#include <sys/_types/_mbstate_t.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct { int quot, rem; } div_t;
typedef struct { long quot, rem; } ldiv_t;
typedef struct { long long quot, rem; } lldiv_t;
#define NULL nullptr
#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1
#define RAND_MAX 0x7fffffff
#define MB_CUR_MAX 1
void *malloc(size_t);
void *calloc(size_t, size_t);
void *realloc(void *, size_t);
void free(void *);
void *aligned_alloc(size_t, size_t);
int posix_memalign(void **, size_t, size_t);
void abort(void) __attribute__((noreturn));
void exit(int) __attribute__((noreturn));
void _Exit(int) __attribute__((noreturn));
int atexit(void (*)(void));
char *getenv(const char *);
int setenv(const char *, const char *, int);
int unsetenv(const char *);
int putenv(char *);
int abs(int);
long labs(long);
long long llabs(long long);
div_t div(int, int);
ldiv_t ldiv(long, long);
lldiv_t lldiv(long long, long long);
int atoi(const char *);
long atol(const char *);
long long atoll(const char *);
double atof(const char *);
long strtol(const char *, char **, int);
long long strtoll(const char *, char **, int);
unsigned long strtoul(const char *, char **, int);
unsigned long long strtoull(const char *, char **, int);
float strtof(const char *, char **);
double strtod(const char *, char **);
long double strtold(const char *, char **);
void qsort(void *, size_t, size_t, int (*)(const void *, const void *));
void *bsearch(const void *, const void *, size_t, size_t, int (*)(const void *, const void *));
int rand(void);
void srand(unsigned);
uint32_t arc4random(void);
void arc4random_buf(void *, size_t);
int mblen(const char *, size_t);
int mbtowc(wchar_t *, const char *, size_t);
int wctomb(char *, wchar_t);
size_t mbstowcs(wchar_t *, const char *, size_t);
size_t wcstombs(char *, const wchar_t *, size_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['string.h'] = r'''#ifndef QM_DSHIM_STRING_H
#define QM_DSHIM_STRING_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void *memcpy(void *, const void *, size_t);
void *memmove(void *, const void *, size_t);
void *memset(void *, int, size_t);
int memcmp(const void *, const void *, size_t);
void *memchr(const void *, int, size_t);
size_t strlen(const char *);
size_t strnlen(const char *, size_t);
int strcmp(const char *, const char *);
int strncmp(const char *, const char *, size_t);
int strcasecmp(const char *, const char *);
int strncasecmp(const char *, const char *, size_t);
char *strcpy(char *, const char *);
char *strncpy(char *, const char *, size_t);
char *strcat(char *, const char *);
char *strncat(char *, const char *, size_t);
char *strchr(const char *, int);
char *strrchr(const char *, int);
char *strstr(const char *, const char *);
char *strdup(const char *);
char *strndup(const char *, size_t);
size_t strlcpy(char *, const char *, size_t);
size_t strlcat(char *, const char *, size_t);
char *strerror(int);
int strerror_r(int, char *, size_t);
size_t strspn(const char *, const char *);
size_t strcspn(const char *, const char *);
char *strpbrk(const char *, const char *);
char *strtok(char *, const char *);
char *strtok_r(char *, const char *, char **);
size_t strxfrm(char *, const char *, size_t);
int strcoll(const char *, const char *);
void *memmem(const void *, size_t, const void *, size_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['stdio.h'] = r'''#ifndef QM_DSHIM_STDIO_H
#define QM_DSHIM_STDIO_H
#include <stddef.h>
#include <stdarg.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct __sFILE FILE;
extern FILE *stdin;
extern FILE *stdout;
extern FILE *stderr;
#define EOF (-1)
#define BUFSIZ 1024
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define FILENAME_MAX 1024
#define L_tmpnam 1024
#define TMP_MAX 308915776
int printf(const char *, ...) __attribute__((format(printf, 1, 2)));
int fprintf(FILE *, const char *, ...) __attribute__((format(printf, 2, 3)));
int sprintf(char *, const char *, ...) __attribute__((format(printf, 2, 3)));
int snprintf(char *, size_t, const char *, ...) __attribute__((format(printf, 3, 4)));
int vprintf(const char *, va_list);
int vfprintf(FILE *, const char *, va_list);
int vsprintf(char *, const char *, va_list);
int vsnprintf(char *, size_t, const char *, va_list);
int fputs(const char *, FILE *);
int puts(const char *);
int fputc(int, FILE *);
int putchar(int);
int fgetc(FILE *);
int getchar(void);
char *fgets(char *, int, FILE *);
size_t fread(void *, size_t, size_t, FILE *);
size_t fwrite(const void *, size_t, size_t, FILE *);
FILE *fopen(const char *, const char *);
FILE *fdopen(int, const char *);
int fclose(FILE *);
int fflush(FILE *);
int fseek(FILE *, long, int);
long ftell(FILE *);
void rewind(FILE *);
int ferror(FILE *);
int feof(FILE *);
void clearerr(FILE *);
int fileno(FILE *);
int remove(const char *);
int rename(const char *, const char *);
void perror(const char *);
int setvbuf(FILE *, char *, int, size_t);
void setbuf(FILE *, char *);
FILE *tmpfile(void);
char *tmpnam(char *);
FILE *popen(const char *, const char *);
int pclose(FILE *);
int sscanf(const char *, const char *, ...);
#ifdef __cplusplus
}
#endif
#endif
'''

F['ctype.h'] = r'''#ifndef QM_DSHIM_CTYPE_H
#define QM_DSHIM_CTYPE_H
/* Values copied verbatim from the tree's REAL Apple Libc header
   .cache/linux/Libc/include/_ctype.h lines 75-95. libc++'s __locale uses
   these Darwin-specific masks under __APPLE__. */
#define _CTYPE_A 0x00000100L
#define _CTYPE_C 0x00000200L
#define _CTYPE_D 0x00000400L
#define _CTYPE_G 0x00000800L
#define _CTYPE_L 0x00001000L
#define _CTYPE_P 0x00002000L
#define _CTYPE_S 0x00004000L
#define _CTYPE_U 0x00008000L
#define _CTYPE_X 0x00010000L
#define _CTYPE_B 0x00020000L
#define _CTYPE_R 0x00040000L
#define _CTYPE_I 0x00080000L
#define _CTYPE_T 0x00100000L
#define _CTYPE_Q 0x00200000L
#define _CTYPE_SW0 0x20000000L
#define _CTYPE_SW1 0x40000000L
#define _CTYPE_SW2 0x80000000L
#define _CTYPE_SW3 0xc0000000L
#define _CTYPE_SWM 0xe0000000L
#define _CTYPE_SWS 30
#ifdef __cplusplus
extern "C" {
#endif
int isalnum(int);
int isalpha(int);
int isblank(int);
int iscntrl(int);
int isdigit(int);
int isgraph(int);
int islower(int);
int isprint(int);
int ispunct(int);
int isspace(int);
int isupper(int);
int isxdigit(int);
int tolower(int);
int toupper(int);
int isascii(int);
int toascii(int);
#ifdef __cplusplus
}
#endif
#endif
'''

F['wctype.h'] = r'''#ifndef QM_DSHIM_WCTYPE_H
#define QM_DSHIM_WCTYPE_H
#include <stddef.h>
#include <stdint.h>
#include <sys/_types/_mbstate_t.h>
typedef unsigned long wctype_t;
typedef int wint_t;
#ifdef __cplusplus
extern "C" {
#endif
int iswalnum(wint_t);
int iswalpha(wint_t);
int iswblank(wint_t);
int iswcntrl(wint_t);
int iswdigit(wint_t);
int iswgraph(wint_t);
int iswlower(wint_t);
int iswprint(wint_t);
int iswpunct(wint_t);
int iswspace(wint_t);
int iswupper(wint_t);
int iswxdigit(wint_t);
wint_t towlower(wint_t);
wint_t towupper(wint_t);
wctype_t wctype(const char *);
int iswctype(wint_t, wctype_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['wchar.h'] = r'''#ifndef QM_DSHIM_WCHAR_H
#define QM_DSHIM_WCHAR_H
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <sys/_types/_mbstate_t.h>
#include <wctype.h>
/* glibc <wchar.h> line 94 forward-declares struct tm. libc++ cwchar and
   ctime both do `using ::tm`; without this the two using-declarations resolve
   to different entities and clang rejects the second one. */
struct tm;
#ifndef WEOF
#define WEOF ((wint_t)-1)
#endif
#define WCHAR_MIN (-0x7fffffff - 1)
#define WCHAR_MAX 0x7fffffff
#ifdef __cplusplus
extern "C" {
#endif
wchar_t *wcschr(const wchar_t *, wchar_t);
wchar_t *wcsrchr(const wchar_t *, wchar_t);
wchar_t *wcspbrk(const wchar_t *, const wchar_t *);
size_t wcscspn(const wchar_t *, const wchar_t *);
size_t wcsspn(const wchar_t *, const wchar_t *);
size_t wcsnrtombs(char *, const wchar_t **, size_t, size_t, mbstate_t *);
size_t wcsftime(wchar_t *, size_t, const wchar_t *, const struct tm *);
size_t wcslen(const wchar_t *);
size_t wcsnlen(const wchar_t *, size_t);
int wcscmp(const wchar_t *, const wchar_t *);
int wcsncmp(const wchar_t *, const wchar_t *, size_t);
wchar_t *wcscpy(wchar_t *, const wchar_t *);
wchar_t *wcsncpy(wchar_t *, const wchar_t *, size_t);
wchar_t *wcscat(wchar_t *, const wchar_t *);
wchar_t *wcsncat(wchar_t *, const wchar_t *, size_t);
wchar_t *wcsstr(const wchar_t *, const wchar_t *);
wchar_t *wcstok(wchar_t *, const wchar_t *, wchar_t **);
size_t wcsxfrm(wchar_t *, const wchar_t *, size_t);
int wcscoll(const wchar_t *, const wchar_t *);
void *wmemcpy(void *, const wchar_t *, size_t);
void *wmemmove(void *, const wchar_t *, size_t);
void *wmemset(wchar_t *, wchar_t, size_t);
int wmemcmp(const wchar_t *, const wchar_t *, size_t);
wchar_t *wmemchr(const wchar_t *, wchar_t, size_t);
long wcstol(const wchar_t *, wchar_t **, int);
unsigned long wcstoul(const wchar_t *, wchar_t **, int);
long long wcstoll(const wchar_t *, wchar_t **, int);
unsigned long long wcstoull(const wchar_t *, wchar_t **, int);
double wcstod(const wchar_t *, wchar_t **);
float wcstof(const wchar_t *, wchar_t **);
long double wcstold(const wchar_t *, wchar_t **);
size_t mbrtowc(wchar_t *, const char *, size_t, mbstate_t *);
size_t wcrtomb(char *, wchar_t, mbstate_t *);
int mbsinit(const mbstate_t *);
size_t mbsrtowcs(wchar_t *, const char **, size_t, mbstate_t *);
size_t wcsrtombs(char *, const wchar_t **, size_t, mbstate_t *);
size_t mbrlen(const char *, size_t, mbstate_t *);
int fwprintf(FILE *, const wchar_t *, ...);
int fwscanf(FILE *, const wchar_t *, ...);
int swprintf(wchar_t *, size_t, const wchar_t *, ...);
int swscanf(const wchar_t *, const wchar_t *, ...);
int vfwprintf(FILE *, const wchar_t *, va_list);
int vfwscanf(FILE *, const wchar_t *, va_list);
int vswprintf(wchar_t *, size_t, const wchar_t *, va_list);
int vswscanf(const wchar_t *, const wchar_t *, va_list);
wint_t fgetwc(FILE *);
wint_t fputwc(wchar_t, FILE *);
wint_t getwc(FILE *);
wint_t putwc(wchar_t, FILE *);
wint_t ungetwc(wint_t, FILE *);
wchar_t *fgetws(wchar_t *, int, FILE *);
int fputws(const wchar_t *, FILE *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['math.h'] = r'''#ifndef QM_DSHIM_MATH_H
#define QM_DSHIM_MATH_H
#define HUGE_VAL (__builtin_huge_val())
#define HUGE_VALF (__builtin_huge_valf())
#define HUGE_VALL (__builtin_huge_vall())
#define INFINITY (__builtin_inff())
#define NAN (__builtin_nanf(""))
#define MATH_ERRNO 1
#define MATH_ERREXCEPT 2
#define math_errhandling (MATH_ERRNO | MATH_ERREXCEPT)
#define FP_NAN 1
#define FP_INFINITE 2
#define FP_ZERO 3
#define FP_SUBNORMAL 4
#define FP_NORMAL 5
#define FP_FAST_FMA 1
#define FP_FAST_FMAF 1
#define FP_ILOGB0 (-2147483647 - 1)
#define FP_ILOGBNAN 2147483647
#define M_E 2.71828182845904523536028747135266250
#define M_LOG2E 1.44269504088896340735992468100189214
#define M_LOG10E 0.434294481903251827651128918916605082
#define M_LN2 0.693147180559945309417232121458176568
#define M_LN10 2.30258509299404568401799145468436421
#define M_PI 3.14159265358979323846264338327950288
#define M_PI_2 1.57079632679489661923132169163975144
#define M_PI_4 0.785398163397448309615660845819875721
#define M_1_PI 0.318309886183790671537767526745028724
#define M_2_PI 0.636619772367581343075535053490057448
#define M_2_SQRTPI 1.12837916709551257389615890312154517
#define M_SQRT2 1.41421356237309504880168872420969808
#define M_SQRT1_2 0.707106781186547524400844362104849039
#define fpclassify(x) __builtin_fpclassify(FP_NAN, FP_INFINITE, FP_NORMAL, FP_SUBNORMAL, FP_ZERO, FP_ZERO, (x))
#define isfinite(x) __builtin_isfinite(x)
#define isinf(x) __builtin_isinf(x)
#define isnan(x) __builtin_isnan(x)
#define isnormal(x) __builtin_isnormal(x)
#define signbit(x) __builtin_signbit(x)
#define isgreater(x, y) __builtin_isgreater((x), (y))
#define isgreaterequal(x, y) __builtin_isgreaterequal((x), (y))
#define isless(x, y) __builtin_isless((x), (y))
#define islessequal(x, y) __builtin_islessequal((x), (y))
#define islessgreater(x, y) __builtin_islessgreater((x), (y))
#define isunordered(x, y) __builtin_isunordered((x), (y))
typedef float float_t;
typedef double double_t;
#ifdef __cplusplus
extern "C" {
#endif
float acosf(float); double acos(double); long double acosl(long double);
float asinf(float); double asin(double); long double asinl(long double);
float atanf(float); double atan(double); long double atanl(long double);
float atan2f(float, float); double atan2(double, double); long double atan2l(long double, long double);
float cosf(float); double cos(double); long double cosl(long double);
float sinf(float); double sin(double); long double sinl(long double);
float tanf(float); double tan(double); long double tanl(long double);
float acoshf(float); double acosh(double); long double acoshl(long double);
float asinhf(float); double asinh(double); long double asinhl(long double);
float atanhf(float); double atanh(double); long double atanhl(long double);
float coshf(float); double cosh(double); long double coshl(long double);
float sinhf(float); double sinh(double); long double sinhl(long double);
float tanhf(float); double tanh(double); long double tanhl(long double);
float expf(float); double exp(double); long double expl(long double);
float exp2f(float); double exp2(double); long double exp2l(long double);
float expm1f(float); double expm1(double); long double expm1l(long double);
float logf(float); double log(double); long double logl(long double);
float log2f(float); double log2(double); long double log2l(long double);
float log10f(float); double log10(double); long double log10l(long double);
float log1pf(float); double log1p(double); long double log1pl(long double);
float logbf(float); double logb(double); long double logbl(long double);
float modff(float, float *); double modf(double, double *); long double modfl(long double, long double *);
float frexpf(float, int *); double frexp(double, int *); long double frexpl(long double, int *);
float ldexpf(float, int); double ldexp(double, int); long double ldexpl(long double, int);
float scalbnf(float, int); double scalbn(double, int); long double scalbnl(long double, int);
float scalblnf(float, long); double scalbln(double, long); long double scalblnl(long double, long);
float fabsf(float); double fabs(double); long double fabsl(long double);
float powf(float, float); double pow(double, double); long double powl(long double, long double);
float sqrtf(float); double sqrt(double); long double sqrtl(long double);
float cbrtf(float); double cbrt(double); long double cbrtl(long double);
float hypotf(float, float); double hypot(double, double); long double hypotl(long double, long double);
float erff(float); double erf(double); long double erfl(long double);
float erfcf(float); double erfc(double); long double erfcl(long double);
float lgammaf(float); double lgamma(double); long double lgammal(long double);
float tgammaf(float); double tgamma(double); long double tgammal(long double);
float ceilf(float); double ceil(double); long double ceill(long double);
float floorf(float); double floor(double); long double floorl(long double);
float truncf(float); double trunc(double); long double truncl(long double);
float roundf(float); double round(double); long double roundl(long double);
long lroundf(float); long lround(double); long long llroundf(float); long long llround(double);
float rintf(float); double rint(double); long double rintl(long double);
long lrintf(float); long lrint(double); long long llrintf(float); long long llrint(double);
float nearbyintf(float); double nearbyint(double); long double nearbyintl(long double);
float fmodf(float, float); double fmod(double, double); long double fmodl(long double, long double);
float remainderf(float, float); double remainder(double, double); long double remainderl(long double, long double);
float copysignf(float, float); double copysign(double, double); long double copysignl(long double, long double);
float nextafterf(float, float); double nextafter(double, double); long double nextafterl(long double, long double);
float fdimf(float, float); double fdim(double, double); long double fdiml(long double, long double);
float fmaxf(float, float); double fmax(double, double); long double fmaxl(long double, long double);
float fminf(float, float); double fmin(double, double); long double fminl(long double, long double);
float fmaf(float, float, float); double fma(double, double, double); long double fmal(long double, long double, long double);
int ilogbf(float); int ilogb(double); int ilogbl(long double);
#ifdef __cplusplus
}
#endif
#endif
'''

F['locale.h'] = r'''#ifndef QM_DSHIM_LOCALE_H
#define QM_DSHIM_LOCALE_H
#define LC_ALL 0
#define LC_COLLATE 1
#define LC_CTYPE 2
#define LC_MONETARY 3
#define LC_NUMERIC 4
#define LC_TIME 5
#define LC_MESSAGES 6
struct lconv {
    char *decimal_point, *thousands_sep, *grouping, *int_curr_symbol;
    char *currency_symbol, *mon_decimal_point, *mon_thousands_sep;
    char *mon_grouping, *positive_sign, *negative_sign;
    char int_frac_digits, frac_digits, p_cs_precedes, p_sep_by_space;
    char n_cs_precedes, n_sep_by_space, p_sign_posn, n_sign_posn;
};
#ifdef __cplusplus
extern "C" {
#endif
char *setlocale(int, const char *);
struct lconv *localeconv(void);
#ifdef __cplusplus
}
#endif
#endif
'''

F['nl_types.h'] = r'''/* Minimal Darwin nl_types declarations (libc++ <locale> pulls this in). */
#ifndef QM_DSHIM_NL_TYPES_H
#define QM_DSHIM_NL_TYPES_H
typedef int nl_catd;
#define NL_CAT_LOCALE 1
#ifdef __cplusplus
extern "C" {
#endif
nl_catd catopen(const char *, int);
char *catgets(nl_catd, int, int, const char *);
int catclose(nl_catd);
#ifdef __cplusplus
}
#endif
#endif
'''

F['xlocale.h'] = r'''/* Minimal Darwin xlocale declarations for libc++'s __APPLE__ locale branch.
   The real tree DOES ship xlocale.h/_xlocale.h/_locale.h in
   .cache/linux/Libc/include, but mixing them with the shim causes duplicate
   lconv/mbstate_t definitions; pulling them in also drags the missing
   malloc/_malloc.h. This header declares only what libc++ actually names. */
#ifndef QM_DSHIM_XLOCALE_H
#define QM_DSHIM_XLOCALE_H
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <sys/_types/_mbstate_t.h>
typedef struct _xlocale *locale_t;
#define LC_COLLATE_MASK (1 << 0)
#define LC_CTYPE_MASK (1 << 1)
#define LC_MESSAGES_MASK (1 << 2)
#define LC_MONETARY_MASK (1 << 3)
#define LC_NUMERIC_MASK (1 << 4)
#define LC_TIME_MASK (1 << 5)
#define LC_ALL_MASK (LC_COLLATE_MASK | LC_CTYPE_MASK | LC_MESSAGES_MASK | \
                     LC_MONETARY_MASK | LC_NUMERIC_MASK | LC_TIME_MASK)
#define LC_GLOBAL_LOCALE ((locale_t)-1)
#define LC_C_LOCALE ((locale_t)0)
#ifdef __cplusplus
extern "C" {
#endif
locale_t newlocale(int, const char *, locale_t);
locale_t duplocale(locale_t);
void freelocale(locale_t);
locale_t uselocale(locale_t);
int ___mb_cur_max(void);
int ___mb_cur_max_l(locale_t);
struct lconv *localeconv_l(locale_t);
float strtof_l(const char *, char **, locale_t);
double strtod_l(const char *, char **, locale_t);
long double strtold_l(const char *, char **, locale_t);
long long strtoll_l(const char *, char **, int, locale_t);
unsigned long long strtoull_l(const char *, char **, int, locale_t);
long strtol_l(const char *, char **, int, locale_t);
unsigned long strtoul_l(const char *, char **, int, locale_t);
int snprintf_l(char *, size_t, locale_t, const char *, ...);
int asprintf_l(char **, locale_t, const char *, ...);
int sscanf_l(const char *, locale_t, const char *, ...);
size_t mbrtowc_l(wchar_t *, const char *, size_t, mbstate_t *, locale_t);
size_t mbrlen_l(const char *, size_t, mbstate_t *, locale_t);
size_t mbsrtowcs_l(wchar_t *, const char **, size_t, mbstate_t *, locale_t);
size_t mbsnrtowcs_l(wchar_t *, const char **, size_t, size_t, mbstate_t *, locale_t);
int mbtowc_l(wchar_t *, const char *, size_t, locale_t);
size_t wcrtomb_l(char *, wchar_t, mbstate_t *, locale_t);
size_t wcsnrtombs_l(char *, const wchar_t **, size_t, size_t, mbstate_t *, locale_t);
int btowc_l(int, locale_t);
int wctob_l(wint_t, locale_t);
int islower_l(int, locale_t);
int isupper_l(int, locale_t);
int isdigit_l(int, locale_t);
int isxdigit_l(int, locale_t);
int toupper_l(int, locale_t);
int tolower_l(int, locale_t);
int strcoll_l(const char *, const char *, locale_t);
size_t strxfrm_l(char *, const char *, size_t, locale_t);
size_t strftime_l(char *, size_t, const char *, const struct tm *, locale_t);
int iswspace_l(wint_t, locale_t);
int iswprint_l(wint_t, locale_t);
int iswcntrl_l(wint_t, locale_t);
int iswupper_l(wint_t, locale_t);
int iswlower_l(wint_t, locale_t);
int iswalpha_l(wint_t, locale_t);
int iswblank_l(wint_t, locale_t);
int iswdigit_l(wint_t, locale_t);
int iswpunct_l(wint_t, locale_t);
int iswxdigit_l(wint_t, locale_t);
wint_t towupper_l(wint_t, locale_t);
wint_t towlower_l(wint_t, locale_t);
int wcscoll_l(const wchar_t *, const wchar_t *, locale_t);
size_t wcsxfrm_l(wchar_t *, const wchar_t *, size_t, locale_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sched.h'] = r'''#ifndef QM_DSHIM_SCHED_H
#define QM_DSHIM_SCHED_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int sched_yield(void);
int sched_get_priority_max(int);
int sched_get_priority_min(int);
#ifdef __cplusplus
}
#endif
#endif
'''

F['time.h'] = r'''#ifndef QM_DSHIM_TIME_H
#define QM_DSHIM_TIME_H
#include <stddef.h>
#include <stdint.h>
typedef long time_t;
typedef long clock_t;
typedef long suseconds_t;
struct timespec { time_t tv_sec; long tv_nsec; };
struct tm {
    int tm_sec, tm_min, tm_hour, tm_mday, tm_mon, tm_year;
    int tm_wday, tm_yday, tm_isdst;
    long tm_gmtoff;
    char *tm_zone;
};
#define CLOCKS_PER_SEC 1000000
#define CLOCK_REALTIME 0
#define CLOCK_MONOTONIC 6
#define TIME_UTC 1
#ifdef __cplusplus
extern "C" {
#endif
clock_t clock(void);
double difftime(time_t, time_t);
time_t mktime(struct tm *);
time_t time(time_t *);
struct tm *localtime(const time_t *);
struct tm *gmtime(const time_t *);
char *asctime(const struct tm *);
char *ctime(const time_t *);
size_t strftime(char *, size_t, const char *, const struct tm *);
int clock_gettime(int, struct timespec *);
int nanosleep(const struct timespec *, struct timespec *);
int timespec_get(struct timespec *, int);
#ifdef __cplusplus
}
#endif
#endif
'''

F['signal.h'] = r'''#ifndef QM_DSHIM_SIGNAL_H
#define QM_DSHIM_SIGNAL_H
typedef int sig_atomic_t;
typedef void (*__sighandler_t)(int);
#define SIG_DFL ((__sighandler_t)0)
#define SIG_IGN ((__sighandler_t)1)
#define SIG_ERR ((__sighandler_t)-1)
#define SIGHUP 1
#define SIGINT 2
#define SIGQUIT 3
#define SIGILL 4
#define SIGTRAP 5
#define SIGABRT 6
#define SIGBUS 10
#define SIGFPE 8
#define SIGKILL 9
#define SIGSEGV 11
#define SIGPIPE 13
#define SIGALRM 14
#define SIGTERM 15
#define SIGCHLD 20
#define SIGSTOP 17
#ifdef __cplusplus
extern "C" {
#endif
__sighandler_t signal(int, __sighandler_t);
int raise(int);
#ifdef __cplusplus
}
#endif
#endif
'''

F['assert.h'] = r'''#ifndef QM_DSHIM_ASSERT_H
#define QM_DSHIM_ASSERT_H
#undef assert
#ifdef NDEBUG
#define assert(e) ((void)0)
#else
extern "C" void __assert_rtn(const char *, const char *, int, const char *);
#define assert(e) ((void)((e) ? 0 : __assert_rtn(__func__, __FILE__, __LINE__, #e)))
#endif
#endif
'''

F['setjmp.h'] = r'''#ifndef QM_DSHIM_SETJMP_H
#define QM_DSHIM_SETJMP_H
typedef long long jmp_buf[24];
#ifdef __cplusplus
extern "C" {
#endif
int setjmp(jmp_buf);
void longjmp(jmp_buf, int) __attribute__((noreturn));
#ifdef __cplusplus
}
#endif
#endif
'''

F['complex.h'] = r'''#ifndef QM_DSHIM_COMPLEX_H
#define QM_DSHIM_COMPLEX_H
#define complex _Complex
#define _Complex_I (0.0f + 1.0fi)
#define I _Complex_I
#ifdef __cplusplus
extern "C" {
#endif
double cabs(double complex);
double carg(double complex);
double cimag(double complex);
double creal(double complex);
double complex conj(double complex);
double complex csqrt(double complex);
#ifdef __cplusplus
}
#endif
#endif
'''

F['fenv.h'] = r'''#ifndef QM_DSHIM_FENV_H
#define QM_DSHIM_FENV_H
typedef struct { unsigned int __fpcr; unsigned int __fpsr; } fenv_t;
typedef unsigned int fexcept_t;
#define FE_INVALID 0x01
#define FE_DIVBYZERO 0x02
#define FE_OVERFLOW 0x04
#define FE_UNDERFLOW 0x08
#define FE_INEXACT 0x10
#define FE_ALL_EXCEPT 0x1f
#define FE_TONEAREST 0
#ifdef __cplusplus
extern "C" {
#endif
int feclearexcept(int);
int feraiseexcept(int);
int fetestexcept(int);
int fegetround(void);
int fesetround(int);
int fegetenv(fenv_t *);
int fesetenv(const fenv_t *);
int feholdexcept(fenv_t *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['uchar.h'] = r'''#ifndef QM_DSHIM_UCHAR_H
#define QM_DSHIM_UCHAR_H
#include <stddef.h>
#include <stdint.h>
#include <sys/_types/_mbstate_t.h>
#ifdef __cplusplus
extern "C" {
#endif
size_t c16rtomb(char *, char16_t, mbstate_t *);
size_t c32rtomb(char *, char32_t, mbstate_t *);
size_t mbrtoc16(char16_t *, const char *, size_t, mbstate_t *);
size_t mbrtoc32(char32_t *, const char *, size_t, mbstate_t *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['unistd.h'] = r'''#ifndef QM_DSHIM_UNISTD_H
#define QM_DSHIM_UNISTD_H
#include <stddef.h>
#include <stdint.h>
#include <sys/_types/_mbstate_t.h>
#define STDIN_FILENO 0
#define STDOUT_FILENO 1
#define STDERR_FILENO 2
#define F_OK 0
#define R_OK 4
#define W_OK 2
#define X_OK 1
#ifdef __cplusplus
extern "C" {
#endif
int close(int);
ssize_t read(int, void *, size_t);
ssize_t write(int, const void *, size_t);
off_t lseek(int, off_t, int);
int access(const char *, int);
int unlink(const char *);
int rmdir(const char *);
unsigned int sleep(unsigned int);
int usleep(unsigned int);
int getpid(void);
int getppid(void);
long sysconf(int);
char *getcwd(char *, size_t);
int chdir(const char *);
int dup(int);
int dup2(int, int);
int pipe(int *);
int fsync(int);
int ftruncate(int, off_t);
int isatty(int);
char *getlogin(void);
const char *getprogname(void);
int setenv(const char *, const char *, int);
int unsetenv(const char *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['pthread.h'] = r'''#ifndef QM_DSHIM_PTHREAD_H
#define QM_DSHIM_PTHREAD_H
#include <stddef.h>
#include <stdint.h>
#include <time.h>
typedef unsigned long pthread_t;
typedef struct { long __sig; char __opaque[64]; } pthread_mutex_t;
typedef struct { long __sig; char __opaque[48]; } pthread_cond_t;
typedef struct { long __sig; char __opaque[56]; } pthread_mutexattr_t;
typedef struct { long __sig; char __opaque[8]; } pthread_condattr_t;
typedef struct { long __sig; char __opaque[88]; } pthread_attr_t;
typedef int pthread_key_t;
typedef struct { long __sig; char __opaque[8]; } pthread_once_t;
#define PTHREAD_MUTEX_NORMAL 0
#define PTHREAD_MUTEX_ERRORCHECK 1
#define PTHREAD_MUTEX_RECURSIVE 2
#define PTHREAD_MUTEX_DEFAULT PTHREAD_MUTEX_NORMAL
#define PTHREAD_CREATE_JOINABLE 1
#define PTHREAD_CREATE_DETACHED 2
#define PTHREAD_ONCE_INIT {0, {0}}
#define PTHREAD_MUTEX_INITIALIZER {0, {0}}
#define PTHREAD_COND_INITIALIZER {0, {0}}
#ifdef __cplusplus
extern "C" {
#endif
int pthread_create(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
int pthread_join(pthread_t, void **);
int pthread_detach(pthread_t);
void pthread_exit(void *) __attribute__((noreturn));
pthread_t pthread_self(void);
int pthread_equal(pthread_t, pthread_t);
int pthread_setname_np(const char *);
int pthread_attr_init(pthread_attr_t *);
int pthread_attr_destroy(pthread_attr_t *);
int pthread_attr_setdetachstate(pthread_attr_t *, int);
int pthread_attr_setstacksize(pthread_attr_t *, size_t);
int pthread_mutex_init(pthread_mutex_t *, const pthread_mutexattr_t *);
int pthread_mutex_lock(pthread_mutex_t *);
int pthread_mutex_trylock(pthread_mutex_t *);
int pthread_mutex_unlock(pthread_mutex_t *);
int pthread_mutex_destroy(pthread_mutex_t *);
int pthread_mutexattr_init(pthread_mutexattr_t *);
int pthread_mutexattr_destroy(pthread_mutexattr_t *);
int pthread_mutexattr_settype(pthread_mutexattr_t *, int);
int pthread_cond_init(pthread_cond_t *, const pthread_condattr_t *);
int pthread_cond_wait(pthread_cond_t *, pthread_mutex_t *);
int pthread_cond_timedwait(pthread_cond_t *, pthread_mutex_t *, const struct timespec *);
int pthread_cond_signal(pthread_cond_t *);
int pthread_cond_broadcast(pthread_cond_t *);
int pthread_cond_destroy(pthread_cond_t *);
int pthread_condattr_init(pthread_condattr_t *);
int pthread_condattr_destroy(pthread_condattr_t *);
int pthread_once(pthread_once_t *, void (*)(void));
int pthread_key_create(pthread_key_t *, void (*)(void *));
int pthread_key_delete(pthread_key_t);
int pthread_setspecific(pthread_key_t, const void *);
void *pthread_getspecific(pthread_key_t);
int pthread_setcancelstate(int, int *);
int pthread_testcancel(void);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sys/types.h'] = r'''#ifndef QM_DSHIM_SYS_TYPES_H
#define QM_DSHIM_SYS_TYPES_H
#include <stdint.h>
#include <stddef.h>
typedef long long off_t;
typedef long long ssize_t;
typedef unsigned long long size_t_alias_unused;
typedef unsigned int mode_t;
typedef unsigned int uid_t;
typedef unsigned int gid_t;
typedef int pid_t;
typedef unsigned long long ino_t;
typedef unsigned int dev_t;
typedef unsigned long long blkcnt_t;
typedef unsigned int blksize_t;
#endif
'''

F['dlfcn.h'] = r'''#ifndef QM_DSHIM_DLFCN_H
#define QM_DSHIM_DLFCN_H
#define RTLD_NOW 0x2
#define RTLD_LAZY 0x1
#define RTLD_LOCAL 0x4
#define RTLD_GLOBAL 0x8
#ifdef __cplusplus
extern "C" {
#endif
void *dlopen(const char *, int);
void *dlsym(void *, const char *);
int dlclose(void *);
char *dlerror(void);
#ifdef __cplusplus
}
#endif
#endif
'''

F['fcntl.h'] = r'''#ifndef QM_DSHIM_FCNTL_H
#define QM_DSHIM_FCNTL_H
#include <sys/types.h>
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 0x200
#define O_TRUNC 0x400
#define O_APPEND 0x8
#define O_NONBLOCK 0x4
#ifdef __cplusplus
extern "C" {
#endif
int open(const char *, int, ...);
int fcntl(int, int, ...);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sys/mman.h'] = r'''#ifndef QM_DSHIM_SYS_MMAN_H
#define QM_DSHIM_SYS_MMAN_H
#include <sys/types.h>
#define PROT_READ 0x1
#define PROT_WRITE 0x2
#define PROT_EXEC 0x4
#define PROT_NONE 0x0
#define MAP_SHARED 0x1
#define MAP_PRIVATE 0x2
#define MAP_ANON 0x1000
#define MAP_FAILED ((void *)-1)
#ifdef __cplusplus
extern "C" {
#endif
void *mmap(void *, size_t, int, int, int, off_t);
int munmap(void *, size_t);
int mprotect(void *, size_t, int);
int msync(void *, size_t, int);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sys/stat.h'] = r'''#ifndef QM_DSHIM_SYS_STAT_H
#define QM_DSHIM_SYS_STAT_H
#include <sys/types.h>
#include <time.h>
struct stat {
    dev_t st_dev; mode_t st_mode; ino_t st_ino; uid_t st_uid; gid_t st_gid;
    dev_t st_rdev; struct timespec st_atimespec, st_mtimespec, st_ctimespec;
    off_t st_size; blkcnt_t st_blocks; blksize_t st_blksize;
};
#define S_IFMT 0170000
#define S_IFDIR 0040000
#define S_IFREG 0100000
#define S_IRUSR 0400
#define S_IWUSR 0200
#define S_IXUSR 0100
#ifdef __cplusplus
extern "C" {
#endif
int stat(const char *, struct stat *);
int fstat(int, struct stat *);
int mkdir(const char *, mode_t);
int chmod(const char *, mode_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sys/time.h'] = r'''#ifndef QM_DSHIM_SYS_TIME_H
#define QM_DSHIM_SYS_TIME_H
#include <sys/types.h>
#include <time.h>
struct timeval { long tv_sec; int tv_usec; };
struct timezone { int tz_minuteswest, tz_dsttime; };
#ifdef __cplusplus
extern "C" {
#endif
int gettimeofday(struct timeval *, void *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['sys/sysctl.h'] = r'''#ifndef QM_DSHIM_SYS_SYSCTL_H
#define QM_DSHIM_SYS_SYSCTL_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int sysctl(int *, unsigned int, void *, size_t *, void *, size_t);
int sysctlbyname(const char *, void *, size_t *, void *, size_t);
#ifdef __cplusplus
}
#endif
#endif
'''

F['execinfo.h'] = r'''#ifndef QM_DSHIM_EXECINFO_H
#define QM_DSHIM_EXECINFO_H
#ifdef __cplusplus
extern "C" {
#endif
int backtrace(void **, int);
char **backtrace_symbols(void *const *, int);
void backtrace_symbols_fd(void *const *, int, int);
#ifdef __cplusplus
}
#endif
#endif
'''

F['mach-o/dyld.h'] = r'''#ifndef QM_DSHIM_MACHO_DYLD_H
#define QM_DSHIM_MACHO_DYLD_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
uint32_t _dyld_image_count(void);
const char *_dyld_get_image_name(uint32_t);
intptr_t _dyld_get_image_vmaddr_slide(uint32_t);
const void *_dyld_get_image_header(uint32_t);
int _NSGetExecutablePath(char *, uint32_t *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['mach-o/loader.h'] = r'''#ifndef QM_DSHIM_MACHO_LOADER_H
#define QM_DSHIM_MACHO_LOADER_H
#include <stdint.h>
#define MH_MAGIC_64 0xfeedfacf
#define MH_BUNDLE 0x8
#define MH_OBJECT 0x1
struct mach_header_64 {
    uint32_t magic; int32_t cputype; int32_t cpusubtype;
    uint32_t filetype; uint32_t ncmds; uint32_t sizeofcmds;
    uint32_t flags; uint32_t reserved;
};
#endif
'''

F['mach-o/getsect.h'] = r'''#ifndef QM_DSHIM_MACHO_GETSECT_H
#define QM_DSHIM_MACHO_GETSECT_H
#include <stdint.h>
#include <stddef.h>
#include <mach-o/loader.h>
#ifdef __cplusplus
extern "C" {
#endif
uint8_t *getsectiondata(const struct mach_header_64 *, const char *, const char *, uint64_t *);
const struct section_64 *getsectbynamefromheader_64(const struct mach_header_64 *, const char *, const char *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['CommonCrypto/CommonDigest.h'] = r'''#ifndef QM_DSHIM_COMMON_DIGEST_H
#define QM_DSHIM_COMMON_DIGEST_H
#include <stdint.h>
#include <stddef.h>
#define CC_SHA1_DIGEST_LENGTH 20
#define CC_SHA256_DIGEST_LENGTH 32
typedef struct { uint32_t count[2]; uint32_t hash[5]; uint32_t wbuf[16]; } CC_SHA1_CTX;
typedef struct { uint32_t count[2]; uint32_t hash[8]; uint32_t wbuf[16]; } CC_SHA256_CTX;
#ifdef __cplusplus
extern "C" {
#endif
int CC_SHA1_Init(CC_SHA1_CTX *);
int CC_SHA1_Update(CC_SHA1_CTX *, const void *, size_t);
int CC_SHA1_Final(unsigned char *, CC_SHA1_CTX *);
unsigned char *CC_SHA1(const void *, size_t, unsigned char *);
int CC_SHA256_Init(CC_SHA256_CTX *);
int CC_SHA256_Update(CC_SHA256_CTX *, const void *, size_t);
int CC_SHA256_Final(unsigned char *, CC_SHA256_CTX *);
unsigned char *CC_SHA256(const void *, size_t, unsigned char *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['objc/message.h'] = r'''#ifndef QM_DSHIM_OBJC_MESSAGE_H
#define QM_DSHIM_OBJC_MESSAGE_H
#include <objc/runtime.h>
#ifdef __cplusplus
extern "C" {
#endif
id objc_msgSend(id, SEL, ...);
id objc_msgSendSuper2(void *, SEL, ...);
void objc_msgSendSuper2_stret(void *, SEL, ...);
#ifdef __cplusplus
}
#endif
#endif
'''

F['Availability.h'] = r'''#ifndef QM_DSHIM_AVAILABILITY_H
#define QM_DSHIM_AVAILABILITY_H
/* libc++ on Apple targets probes for availability annotations. The Debian
   __config_site already defines _LIBCPP_HAS_NO_VENDOR_AVAILABILITY_ANNOTATIONS,
   so no macros are needed here; this header only satisfies __has_include. */
#endif
'''

F['TargetConditionals.h'] = r'''#ifndef QM_DSHIM_TARGETCONDITIONALS_H
#define QM_DSHIM_TARGETCONDITIONALS_H
#define TARGET_OS_IPHONE 1
#define TARGET_OS_IOS 1
#define TARGET_OS_MAC 0
#define TARGET_OS_SIMULATOR 0
#define TARGET_CPU_ARM64 1
#endif
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--linux-out', default='$HOME_LINUX/ios-darwin-shim')
    ap.add_argument('--win-out', default='$PROJECT/tools/ios-darwin-shim')
    args = ap.parse_args()

    for out in (Path(args.linux_out), Path(args.win_out)):
        for rel, body in F.items():
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
        print('WROTE', out, 'headers=', len(F))


if __name__ == '__main__':
    main()
