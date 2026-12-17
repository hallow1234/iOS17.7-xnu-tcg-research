#!/usr/bin/env python3
"""A declaration-only Darwin sysroot, enough to compile the guest-side Metal client on Linux.

Why this exists: QemuMetalRemote.cpp is the one implementation of "a Metal device whose work happens
somewhere else" that this project already has, 1383 lines of it, and the whole remaining path to S4
runs through it. It includes libc++, and libc++ includes the C library, so building it for
arm64-apple-ios needs headers a Linux host does not have. Getting an iOS SDK would solve that and is
exactly what is unavailable, so the headers are written here instead.

What makes this tractable is that a bundle needs no implementations: the link uses
-undefined dynamic_lookup, so every libSystem symbol is bound at load time inside the guest by its own
libSystem. Only declarations are required. Three rules follow, and they are the whole design:

  * every header here is prototypes, typedefs and constants, never code;
  * types are declared outside `extern "C"` and only functions inside it. This is not style: a class
    type declared inside a linkage specification cannot be named by `using ::tm` from two namespaces,
    and libc++ does exactly that from <ctime> and <cwchar>. Declaring the type outside makes both
    using-declarations name one entity, and the functions keep C linkage so the symbols resolve;
  * the few types that cross into the guest kernel or libSystem by value must have Darwin's real size
    and alignment, because libSystem writes into them. check_layout.cpp pins them, so a wrong number
    is a build failure and not silent corruption at run time.

usage: ios-sysroot.py [--root DIR] [--check] [--compile FILE ...] [--include DIR ...]
"""
import argparse
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT = Path('$BUILD_ROOT/qemu/tree/build/ios-sysroot')
LIBCXX = Path('/usr/include/c++/v1')

HEADERS = {}

HEADERS['sys/cdefs.h'] = r'''#ifndef _CDEFS_H_
#define _CDEFS_H_
#ifdef __cplusplus
#  define __BEGIN_DECLS extern "C" {
#  define __END_DECLS }
#else
#  define __BEGIN_DECLS
#  define __END_DECLS
#endif
#define __P(protos) protos
#define __CONCAT(x,y) x ## y
#define __STRING(x) #x
#define __const const
#define __signed signed
#define __volatile volatile
#define __dead2 __attribute__((noreturn))
#define __pure2 __attribute__((const))
#define __unused __attribute__((unused))
#define __used __attribute__((used))
#define __deprecated __attribute__((deprecated))
#define __restrict restrict
#define __header_inline static __inline__
#define __DARWIN_ALIAS(sym)
#define __DARWIN_ALIAS_C(sym)
#define __DARWIN_ALIAS_I(sym)
#define __DARWIN_INODE64(sym)
#define __DARWIN_64_BIT_INO_T(sym)
#define __API_AVAILABLE(...)
#define __API_DEPRECATED(...)
#define __OSX_AVAILABLE_STARTING(...)
#define __OSX_AVAILABLE_BUT_DEPRECATED(...)
#ifndef __has_builtin
#  define __has_builtin(x) 0
#endif
#define __DARWIN_NULL ((void*)0)
#endif
'''

HEADERS['sys/types.h'] = r'''#ifndef _SYS_TYPES_H_
#define _SYS_TYPES_H_
#include <sys/cdefs.h>
#include <stddef.h>
#include <stdint.h>
typedef unsigned char      u_char;
typedef unsigned short     u_short;
typedef unsigned int       u_int;
typedef unsigned long      u_long;
typedef char *             caddr_t;
typedef long               ssize_t;
typedef long long          off_t;
typedef int                pid_t;
typedef unsigned int       uid_t;
typedef unsigned int       gid_t;
typedef int                dev_t;
typedef unsigned short     mode_t;
typedef unsigned short     nlink_t;
typedef uint64_t           ino_t;
typedef int64_t            blkcnt_t;
typedef int32_t            blksize_t;
typedef long               time_t;
typedef unsigned long      clock_t;
typedef int32_t            key_t;
typedef unsigned int       useconds_t;
typedef int32_t            suseconds_t;
typedef struct __darwin_sigset { uint32_t __val; } sigset_t;
/* wint_t lives here rather than only in <stddef.h>: clang's own <stddef.h> is the one found for that
   name (its resource directory precedes the sysroot in the search order) and it does not declare
   wint_t, so anything that needs wint_t has to get it from a header the sysroot does own. */
typedef __WINT_TYPE__ wint_t;
/* Darwin's internal spellings (arm/_types.h). libc++ names __uint32_t directly when it builds
   locale::ctype::mask under __APPLE__, so the double-underscore typedefs have to exist too. */
typedef __INT8_TYPE__   __int8_t;
typedef __INT16_TYPE__  __int16_t;
typedef __INT32_TYPE__  __int32_t;
typedef __INT64_TYPE__  __int64_t;
typedef __UINT8_TYPE__  __uint8_t;
typedef __UINT16_TYPE__ __uint16_t;
typedef __UINT32_TYPE__ __uint32_t;
typedef __UINT64_TYPE__ __uint64_t;
typedef long            __darwin_time_t;
typedef int             __darwin_ct_rune_t;
typedef unsigned int    __darwin_wctype_t;
#endif
'''

HEADERS['stddef.h'] = r'''#ifndef _STDDEF_H_
#define _STDDEF_H_
#define NULL ((void*)0)
typedef __SIZE_TYPE__ size_t;
typedef __PTRDIFF_TYPE__ ptrdiff_t;
typedef __WINT_TYPE__ wint_t;
#ifndef __cplusplus
typedef __WCHAR_TYPE__ wchar_t;
#endif
#define offsetof(t, m) __builtin_offsetof(t, m)
typedef struct { long long __ll; long double __ld; } max_align_t;
#endif
'''

HEADERS['stdint.h'] = r'''#ifndef _STDINT_H_
#define _STDINT_H_
typedef __INT8_TYPE__   int8_t;
typedef __INT16_TYPE__  int16_t;
typedef __INT32_TYPE__  int32_t;
typedef __INT64_TYPE__  int64_t;
typedef __UINT8_TYPE__  uint8_t;
typedef __UINT16_TYPE__ uint16_t;
typedef __UINT32_TYPE__ uint32_t;
typedef __UINT64_TYPE__ uint64_t;
typedef __INTPTR_TYPE__  intptr_t;
typedef __UINTPTR_TYPE__ uintptr_t;
typedef __INTMAX_TYPE__  intmax_t;
typedef __UINTMAX_TYPE__ uintmax_t;
typedef int8_t   int_least8_t;
typedef int16_t  int_least16_t;
typedef int32_t  int_least32_t;
typedef int64_t  int_least64_t;
typedef uint8_t  uint_least8_t;
typedef uint16_t uint_least16_t;
typedef uint32_t uint_least32_t;
typedef uint64_t uint_least64_t;
typedef int8_t   int_fast8_t;
typedef int16_t  int_fast16_t;
typedef int32_t  int_fast32_t;
typedef int64_t  int_fast64_t;
typedef uint8_t  uint_fast8_t;
typedef uint16_t uint_fast16_t;
typedef uint32_t uint_fast32_t;
typedef uint64_t uint_fast64_t;
#define INT8_MIN (-128)
#define INT8_MAX 127
#define UINT8_MAX 255
#define INT16_MIN (-32768)
#define INT16_MAX 32767
#define UINT16_MAX 65535
#define INT32_MIN (-2147483647-1)
#define INT32_MAX 2147483647
#define UINT32_MAX 4294967295U
#define INT64_MIN (-9223372036854775807LL-1LL)
#define INT64_MAX 9223372036854775807LL
#define UINT64_MAX 18446744073709551615ULL
#define INTPTR_MIN INT64_MIN
#define INTPTR_MAX INT64_MAX
#define UINTPTR_MAX UINT64_MAX
#define INTMAX_MIN INT64_MIN
#define INTMAX_MAX INT64_MAX
#define UINTMAX_MAX UINT64_MAX
#define PTRDIFF_MIN INT64_MIN
#define PTRDIFF_MAX INT64_MAX
#define SIZE_MAX UINT64_MAX
#define SIG_ATOMIC_MIN INT32_MIN
#define SIG_ATOMIC_MAX INT32_MAX
#define WINT_MIN 0U
#define WINT_MAX 4294967295U
#define INT8_C(v) v
#define INT16_C(v) v
#define INT32_C(v) v
#define INT64_C(v) v ## LL
#define UINT8_C(v) v
#define UINT16_C(v) v
#define UINT32_C(v) v ## U
#define UINT64_C(v) v ## ULL
#define INTMAX_C(v) v ## LL
#define UINTMAX_C(v) v ## ULL
#endif
'''

HEADERS['stdbool.h'] = r'''#ifndef _STDBOOL_H_
#define _STDBOOL_H_
#ifndef __cplusplus
#  define bool  _Bool
#  define true  1
#  define false 0
#endif
#define __bool_true_false_are_defined 1
#endif
'''

HEADERS['limits.h'] = r'''#ifndef _LIMITS_H_
#define _LIMITS_H_
#define CHAR_BIT 8
#define SCHAR_MIN (-128)
#define SCHAR_MAX 127
#define UCHAR_MAX 255
#define CHAR_MIN (-128)
#define CHAR_MAX 127
#define SHRT_MIN (-32768)
#define SHRT_MAX 32767
#define USHRT_MAX 65535
#define INT_MIN (-2147483647-1)
#define INT_MAX 2147483647
#define UINT_MAX 4294967295U
#define LONG_MIN (-9223372036854775807L-1L)
#define LONG_MAX 9223372036854775807L
#define ULONG_MAX 18446744073709551615UL
#define LLONG_MIN (-9223372036854775807LL-1LL)
#define LLONG_MAX 9223372036854775807LL
#define ULLONG_MAX 18446744073709551615ULL
#define MB_LEN_MAX 6
#define PATH_MAX 1024
#define NAME_MAX 255
#endif
'''

HEADERS['string.h'] = r'''#ifndef _STRING_H_
#define _STRING_H_
#include <sys/cdefs.h>
#include <stddef.h>
__BEGIN_DECLS
void *memchr(const void *, int, size_t);
int   memcmp(const void *, const void *, size_t);
void *memcpy(void *, const void *, size_t);
void *memmove(void *, const void *, size_t);
void *memset(void *, int, size_t);
void *memccpy(void *, const void *, int, size_t);
char *stpcpy(char *, const char *);
char *stpncpy(char *, const char *, size_t);
char *strcat(char *, const char *);
char *strchr(const char *, int);
int   strcmp(const char *, const char *);
int   strcoll(const char *, const char *);
char *strcpy(char *, const char *);
size_t strcspn(const char *, const char *);
char *strdup(const char *);
size_t strlen(const char *);
size_t strnlen(const char *, size_t);
char *strncat(char *, const char *, size_t);
int   strncmp(const char *, const char *, size_t);
char *strncpy(char *, const char *, size_t);
char *strpbrk(const char *, const char *);
char *strrchr(const char *, int);
size_t strspn(const char *, const char *);
char *strstr(const char *, const char *);
char *strtok(char *, const char *);
char *strtok_r(char *, const char *, char **);
size_t strxfrm(char *, const char *, size_t);
int   strerror_r(int, char *, size_t);
char *strerror(int);
int   strcasecmp(const char *, const char *);
int   strncasecmp(const char *, const char *, size_t);
char *strsignal(int);
void  bzero(void *, size_t);
void  bcopy(const void *, void *, size_t);
size_t strlcat(char *, const char *, size_t);
size_t strlcpy(char *, const char *, size_t);
__END_DECLS
#endif
'''

HEADERS['stdlib.h'] = r'''#ifndef _STDLIB_H_
#define _STDLIB_H_
#include <sys/cdefs.h>
#include <stddef.h>
typedef struct { int quot, rem; } div_t;
typedef struct { long quot, rem; } ldiv_t;
typedef struct { long long quot, rem; } lldiv_t;
__BEGIN_DECLS
void  abort(void) __attribute__((noreturn));
int   abs(int);
long  labs(long);
long long llabs(long long);
div_t  div(int, int);
ldiv_t ldiv(long, long);
lldiv_t lldiv(long long, long long);
void *malloc(size_t);
void *calloc(size_t, size_t);
void *realloc(void *, size_t);
void  free(void *);
void *valloc(size_t);
void *aligned_alloc(size_t, size_t);
int   posix_memalign(void **, size_t, size_t);
void  exit(int) __attribute__((noreturn));
void  _exit(int) __attribute__((noreturn));
void  atexit(void (*)(void));
char *getenv(const char *);
int   setenv(const char *, const char *, int);
int   unsetenv(const char *);
int   putenv(char *);
int   system(const char *);
int   atoi(const char *);
long  atol(const char *);
long long atoll(const char *);
double atof(const char *);
long  strtol(const char *, char **, int);
unsigned long strtoul(const char *, char **, int);
long long strtoll(const char *, char **, int);
unsigned long long strtoull(const char *, char **, int);
double strtod(const char *, char **);
float  strtof(const char *, char **);
int   rand(void);
void  srand(unsigned);
long  random(void);
void  srandom(unsigned);
void  qsort(void *, size_t, size_t, int (*)(const void *, const void *));
void *bsearch(const void *, const void *, size_t, size_t, int (*)(const void *, const void *));
char *realpath(const char *, char *);
int   mkstemp(char *);
char *mktemp(char *);
size_t __ctype_get_mb_cur_max(void);
__END_DECLS
#endif
'''

HEADERS['stdio.h'] = r'''#ifndef _STDIO_H_
#define _STDIO_H_
#include <sys/cdefs.h>
#include <stddef.h>
#include <stdarg.h>
#include <sys/types.h>
typedef struct __sFILE FILE;
typedef long fpos_t;
__BEGIN_DECLS
extern FILE *__stdinp;
extern FILE *__stdoutp;
extern FILE *__stderrp;
int    fclose(FILE *);
int    fflush(FILE *);
FILE  *fopen(const char *, const char *);
FILE  *fdopen(int, const char *);
FILE  *freopen(const char *, const char *, FILE *);
size_t fread(void *, size_t, size_t, FILE *);
size_t fwrite(const void *, size_t, size_t, FILE *);
int    fseek(FILE *, long, int);
long   ftell(FILE *);
int    fseeko(FILE *, off_t, int);
off_t  ftello(FILE *);
void   rewind(FILE *);
int    fgetc(FILE *);
int    getc(FILE *);
int    getchar(void);
int    ungetc(int, FILE *);
int    fputc(int, FILE *);
int    putc(int, FILE *);
int    putchar(int);
char  *fgets(char *, int, FILE *);
int    fputs(const char *, FILE *);
int    puts(const char *);
int    printf(const char *, ...);
int    fprintf(FILE *, const char *, ...);
int    sprintf(char *, const char *, ...);
int    snprintf(char *, size_t, const char *, ...);
int    vprintf(const char *, va_list);
int    vfprintf(FILE *, const char *, va_list);
int    vsprintf(char *, const char *, va_list);
int    vsnprintf(char *, size_t, const char *, va_list);
int    scanf(const char *, ...);
int    sscanf(const char *, const char *, ...);
void   perror(const char *);
int    remove(const char *);
int    rename(const char *, const char *);
FILE  *tmpfile(void);
int    feof(FILE *);
int    ferror(FILE *);
void   clearerr(FILE *);
int    fileno(FILE *);
int    setvbuf(FILE *, char *, int, size_t);
int    vasprintf(char **, const char *, va_list);
int    asprintf(char **, const char *, ...);
__END_DECLS
#define stdin  __stdinp
#define stdout __stdoutp
#define stderr __stderrp
#define EOF (-1)
#define BUFSIZ 1024
#define FILENAME_MAX 1024
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define L_tmpnam 1024
#endif
'''

HEADERS['wchar.h'] = r'''#ifndef _WCHAR_H_
#define _WCHAR_H_
#include <sys/cdefs.h>
#include <stddef.h>
#include <stdarg.h>
/* Darwin's <wchar.h> pulls in <stdio.h> and <time.h>, and libc++ relies on that: its <cwchar> does
   `using ::FILE` and `using ::tm` right after including this header. Left out, those two become
   unresolved using-declarations, and a later resolved one in <cstdio>/<ctime> collides with them. */
#include <stdio.h>
#include <time.h>
typedef int mbstate_t;
__BEGIN_DECLS
wchar_t *wcscat(wchar_t *, const wchar_t *);
wchar_t *wcschr(const wchar_t *, wchar_t);
int      wcscmp(const wchar_t *, const wchar_t *);
wchar_t *wcscpy(wchar_t *, const wchar_t *);
size_t   wcscspn(const wchar_t *, const wchar_t *);
size_t   wcslen(const wchar_t *);
wchar_t *wcsncat(wchar_t *, const wchar_t *, size_t);
int      wcsncmp(const wchar_t *, const wchar_t *, size_t);
wchar_t *wcsncpy(wchar_t *, const wchar_t *, size_t);
wchar_t *wcspbrk(const wchar_t *, const wchar_t *);
wchar_t *wcsrchr(const wchar_t *, wchar_t);
size_t   wcsspn(const wchar_t *, const wchar_t *);
wchar_t *wcsstr(const wchar_t *, const wchar_t *);
wchar_t *wcstok(wchar_t *, const wchar_t *, wchar_t **);
wchar_t *wmemchr(const wchar_t *, wchar_t, size_t);
int      wmemcmp(const wchar_t *, const wchar_t *, size_t);
wchar_t *wmemcpy(wchar_t *, const wchar_t *, size_t);
wchar_t *wmemmove(wchar_t *, const wchar_t *, size_t);
wchar_t *wmemset(wchar_t *, wchar_t, size_t);
int      fwide(FILE *, int);
wint_t   fgetwc(FILE *);
wint_t   getwc(FILE *);
wint_t   getwchar(void);
wint_t   fputwc(wchar_t, FILE *);
wint_t   putwc(wchar_t, FILE *);
wint_t   putwchar(wchar_t);
wchar_t *fgetws(wchar_t *, int, FILE *);
int      fputws(const wchar_t *, FILE *);
int      fwprintf(FILE *, const wchar_t *, ...);
int      fwscanf(FILE *, const wchar_t *, ...);
int      swprintf(wchar_t *, size_t, const wchar_t *, ...);
int      swscanf(const wchar_t *, const wchar_t *, ...);
int      vfwprintf(FILE *, const wchar_t *, va_list);
int      vswprintf(wchar_t *, size_t, const wchar_t *, va_list);
wint_t   ungetwc(wint_t, FILE *);
size_t   wcsftime(wchar_t *, size_t, const wchar_t *, const struct tm *);
size_t   mbrtowc(wchar_t *, const char *, size_t, mbstate_t *);
size_t   wcrtomb(char *, wchar_t, mbstate_t *);
size_t   mbsrtowcs(wchar_t *, const char **, size_t, mbstate_t *);
size_t   wcsrtombs(char *, const wchar_t **, size_t, mbstate_t *);
int      mbtowc(wchar_t *, const char *, size_t);
int      wctomb(char *, wchar_t);
double   wcstod(const wchar_t *, wchar_t **);
long     wcstol(const wchar_t *, wchar_t **, int);
unsigned long wcstoul(const wchar_t *, wchar_t **, int);
__END_DECLS
#ifndef WEOF
#  define WEOF ((wint_t)-1)
#endif
#ifndef WCHAR_MIN
#  define WCHAR_MIN (-2147483647-1)
#  define WCHAR_MAX 2147483647
#endif
#endif
'''

HEADERS['ctype.h'] = r'''#ifndef _CTYPE_H_
#define _CTYPE_H_
#include <sys/cdefs.h>
__BEGIN_DECLS
int isalnum(int); int isalpha(int); int isblank(int); int iscntrl(int);
int isdigit(int); int isgraph(int); int islower(int); int isprint(int);
int ispunct(int); int isspace(int); int isupper(int); int isxdigit(int);
int tolower(int); int toupper(int);
int isascii(int); int toascii(int);
__END_DECLS
/* Darwin's character-class bits. libc++'s <cctype> and <locale> name these directly under __APPLE__
   (locale::ctype::mask is built from them), so they are part of the required surface, not decoration. */
#define _CTYPE_A  0x00000100L
#define _CTYPE_C  0x00000200L
#define _CTYPE_D  0x00000400L
#define _CTYPE_G  0x00000800L
#define _CTYPE_L  0x00001000L
#define _CTYPE_P  0x00002000L
#define _CTYPE_S  0x00004000L
#define _CTYPE_U  0x00008000L
#define _CTYPE_X  0x00010000L
#define _CTYPE_B  0x00020000L
#define _CTYPE_R  0x00040000L
#define _CTYPE_I  0x00080000L
#define _CTYPE_T  0x00100000L
#define _CTYPE_Q  0x00200000L
#endif
'''

HEADERS['errno.h'] = r'''#ifndef _ERRNO_H_
#define _ERRNO_H_
#include <sys/cdefs.h>
__BEGIN_DECLS
int *__error(void);
__END_DECLS
#define errno (*__error())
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
#define EDEADLK 11
#define ENOMEM 12
#define EACCES 13
#define EFAULT 14
#define ENOTBLK 15
#define EBUSY 16
#define EEXIST 17
#define EXDEV 18
#define ENODEV 19
#define ENOTDIR 20
#define EISDIR 21
#define EINVAL 22
#define ENFILE 23
#define EMFILE 24
#define ENOTTY 25
#define ETXTBSY 26
#define EFBIG 27
#define ENOSPC 28
#define ESPIPE 29
#define EROFS 30
#define EMLINK 31
#define EPIPE 32
#define EDOM 33
#define ERANGE 34
#define EAGAIN 35
#define EINPROGRESS 36
#define EALREADY 37
#define ENOTSOCK 38
#define EDESTADDRREQ 39
#define EMSGSIZE 40
#define EPROTOTYPE 41
#define ENOPROTOOPT 42
#define EPROTONOSUPPORT 43
#define ENOTSUP 45
#define EOPNOTSUPP 102
#define EAFNOSUPPORT 47
#define EADDRINUSE 48
#define EADDRNOTAVAIL 49
#define ENETDOWN 50
#define ENETUNREACH 51
#define ECONNABORTED 53
#define ECONNRESET 54
#define ENOBUFS 55
#define EISCONN 56
#define ENOTCONN 57
#define ETIMEDOUT 60
#define ECONNREFUSED 61
#define ELOOP 62
#define ENAMETOOLONG 63
#define EHOSTDOWN 64
#define EHOSTUNREACH 65
#define ENOTEMPTY 66
#define EDQUOT 69
#define ESTALE 70
#define ENOLCK 77
#define ENOSYS 78
#define EOVERFLOW 84
#define ECANCELED 89
#define EILSEQ 92
#define EBADMSG 94
#define EMULTIHOP 95
#define ENODATA 96
#define ENOLINK 97
#define ENOSR 98
#define ENOSTR 99
#define EPROTO 100
#define ETIME 101
#endif
'''

HEADERS['time.h'] = r'''#ifndef _TIME_H_
#define _TIME_H_
#include <sys/cdefs.h>
#include <sys/types.h>
#include <stdint.h>
#include <stddef.h>
struct timespec { time_t tv_sec; long tv_nsec; };
struct tm {
    int tm_sec, tm_min, tm_hour, tm_mday, tm_mon, tm_year, tm_wday, tm_yday, tm_isdst;
    long tm_gmtoff;
    char *tm_zone;
};
typedef int clockid_t;
__BEGIN_DECLS
time_t time(time_t *);
clock_t clock(void);
double difftime(time_t, time_t);
time_t mktime(struct tm *);
struct tm *gmtime(const time_t *);
struct tm *localtime(const time_t *);
struct tm *gmtime_r(const time_t *, struct tm *);
struct tm *localtime_r(const time_t *, struct tm *);
size_t strftime(char *, size_t, const char *, const struct tm *);
char *ctime(const time_t *);
char *ctime_r(const time_t *, char *);
char *asctime(const struct tm *);
int nanosleep(const struct timespec *, struct timespec *);
int clock_gettime(clockid_t, struct timespec *);
int clock_getres(clockid_t, struct timespec *);
uint64_t clock_gettime_nsec_np(clockid_t);
int timespec_get(struct timespec *, int);
__END_DECLS
#define CLOCKS_PER_SEC 1000000
#define CLOCK_REALTIME 0
#define CLOCK_MONOTONIC 6
/* CLOCK_UPTIME_RAW is Darwin's; QemuMetalRemote.cpp times its waits with it. The number is Darwin's
   value, which matters because it is passed straight to clock_gettime. */
#define CLOCK_UPTIME_RAW 8
#define CLOCK_MONOTONIC_RAW 4
#define CLOCK_PROCESS_CPUTIME_ID 12
#define CLOCK_THREAD_CPUTIME_ID 16
#define TIME_UTC 1
#endif
'''

HEADERS['sys/time.h'] = r'''#ifndef _SYS_TIME_H_
#define _SYS_TIME_H_
#include <sys/cdefs.h>
#include <sys/types.h>
struct timeval { time_t tv_sec; suseconds_t tv_usec; };
struct timezone { int tz_minuteswest; int tz_dsttime; };
__BEGIN_DECLS
int gettimeofday(struct timeval *, void *);
int settimeofday(const struct timeval *, const struct timezone *);
int utimes(const char *, const struct timeval *);
__END_DECLS
#endif
'''

HEADERS['signal.h'] = r'''#ifndef _SIGNAL_H_
#define _SIGNAL_H_
#include <sys/cdefs.h>
typedef int sig_atomic_t;
typedef void (*sig_t)(int);
__BEGIN_DECLS
sig_t signal(int, sig_t);
int raise(int);
int kill(int, int);
__END_DECLS
#define SIGINT 2
#define SIGILL 4
#define SIGABRT 6
#define SIGFPE 8
#define SIGKILL 9
#define SIGSEGV 11
#define SIGPIPE 13
#define SIGALRM 14
#define SIGTERM 15
#define SIG_DFL ((sig_t)0)
#define SIG_IGN ((sig_t)1)
#endif
'''

HEADERS['math.h'] = r'''#ifndef _MATH_H_
#define _MATH_H_
#include <sys/cdefs.h>
#define HUGE_VAL  (__builtin_huge_val())
#define HUGE_VALF (__builtin_huge_valf())
#define INFINITY  (__builtin_inff())
#define NAN       (__builtin_nanf(""))
#define FP_NAN       0
#define FP_INFINITE  1
#define FP_ZERO      2
#define FP_SUBNORMAL 3
#define FP_NORMAL    4
#define isnan(x)      __builtin_isnan(x)
#define isinf(x)      __builtin_isinf(x)
#define isfinite(x)   __builtin_isfinite(x)
#define isnormal(x)   __builtin_isnormal(x)
#define signbit(x)    __builtin_signbit(x)
#define fpclassify(x) __builtin_fpclassify(FP_NAN, FP_INFINITE, FP_NORMAL, FP_SUBNORMAL, FP_ZERO, (x))
#define isgreater(x,y)  __builtin_isgreater((x),(y))
#define isgreaterequal(x,y) __builtin_isgreaterequal((x),(y))
#define isless(x,y)  __builtin_isless((x),(y))
#define islessequal(x,y) __builtin_islessequal((x),(y))
#define islessgreater(x,y) __builtin_islessgreater((x),(y))
#define isunordered(x,y) __builtin_isunordered((x),(y))
__BEGIN_DECLS
double acos(double); double asin(double); double atan(double); double atan2(double, double);
double cos(double); double sin(double); double tan(double);
double acosh(double); double asinh(double); double atanh(double);
double cosh(double); double sinh(double); double tanh(double);
double exp(double); double exp2(double); double expm1(double);
double log(double); double log10(double); double log2(double); double log1p(double);
double pow(double, double); double sqrt(double); double cbrt(double);
double ceil(double); double floor(double); double round(double); double trunc(double);
double rint(double); double nearbyint(double);
double fabs(double); double fmod(double); double remainder(double, double);
double copysign(double, double); double fdim(double, double); double fmax(double, double);
double fmin(double, double); double hypot(double, double);
double ldexp(double, int); double frexp(double, int *);
double modf(double, double *); double scalbn(double, int);
long lround(double); long long llround(double);
float fabsf(float); float sqrtf(float); float floorf(float); float ceilf(float);
float sinf(float); float cosf(float); float powf(float, float); float fmodf(float, float);
__END_DECLS
#endif
'''

HEADERS['unistd.h'] = r'''#ifndef _UNISTD_H_
#define _UNISTD_H_
#include <sys/cdefs.h>
#include <sys/types.h>
#include <stddef.h>
__BEGIN_DECLS
ssize_t read(int, void *, size_t);
ssize_t write(int, const void *, size_t);
int     close(int);
off_t   lseek(int, off_t, int);
int     unlink(const char *);
int     access(const char *, int);
int     rmdir(const char *);
int     chdir(const char *);
char   *getcwd(char *, size_t);
int     getpid(void);
int     getppid(void);
unsigned int sleep(unsigned int);
int     usleep(useconds_t);
int     pipe(int *);
int     dup(int);
int     dup2(int, int);
int     fsync(int);
int     ftruncate(int, off_t);
int     truncate(const char *, off_t);
int     getpagesize(void);
long    sysconf(int);
int     isatty(int);
char   *ttyname(int);
unsigned int alarm(unsigned int);
int     gethostname(char *, size_t);
__END_DECLS
#define R_OK 4
#define W_OK 2
#define X_OK 1
#define F_OK 0
#define STDIN_FILENO  0
#define STDOUT_FILENO 1
#define STDERR_FILENO 2
#define _SC_PAGESIZE 29
#define _SC_PAGE_SIZE 29
#endif
'''

HEADERS['fcntl.h'] = r'''#ifndef _FCNTL_H_
#define _FCNTL_H_
#include <sys/cdefs.h>
#include <sys/types.h>
__BEGIN_DECLS
int open(const char *, int, ...);
int creat(const char *, mode_t);
int fcntl(int, int, ...);
__END_DECLS
#define O_RDONLY   0x0000
#define O_WRONLY   0x0001
#define O_RDWR     0x0002
#define O_ACCMODE  0x0003
#define O_NONBLOCK 0x0004
#define O_APPEND   0x0008
#define O_CREAT    0x0200
#define O_TRUNC    0x0400
#define O_EXCL     0x0800
#define O_SHLOCK   0x0010
#define O_EXLOCK   0x0020
#define O_NOFOLLOW 0x0100
#define O_CLOEXEC  0x1000000
#define F_DUPFD  0
#define F_GETFD  1
#define F_SETFD  2
#define F_GETFL  3
#define F_SETFL  4
#define F_GETLK  7
#define F_SETLK  8
#define FD_CLOEXEC 1
#endif
'''

HEADERS['dlfcn.h'] = r'''#ifndef _DLFCN_H_
#define _DLFCN_H_
#include <sys/cdefs.h>
__BEGIN_DECLS
void *dlopen(const char *, int);
void *dlsym(void *, const char *);
int   dlclose(void *);
char *dlerror(void);
void *dladdr(const void *, void *);
__END_DECLS
#define RTLD_LAZY   0x1
#define RTLD_NOW    0x2
#define RTLD_LOCAL  0x4
#define RTLD_GLOBAL 0x8
#define RTLD_NOLOAD 0x10
#define RTLD_NODELETE 0x80
#define RTLD_DEFAULT ((void *)-2)
#define RTLD_NEXT    ((void *)-1)
#endif
'''

HEADERS['pthread.h'] = r'''/* Darwin's opaque pthread types, sized exactly: libc++ keeps a std::mutex inline, so a smaller
   pthread_mutex_t here would let libSystem write past it. */
#ifndef _PTHREAD_H_
#define _PTHREAD_H_
#include <sys/cdefs.h>
#include <sys/types.h>
#include <stdint.h>
#include <time.h>
struct _opaque_pthread_t;
typedef struct _opaque_pthread_t *pthread_t;
typedef unsigned long pthread_key_t;
typedef struct _opaque_pthread_attr_t      { long __sig; char __opaque[56];  } pthread_attr_t;
typedef struct _opaque_pthread_mutex_t     { long __sig; char __opaque[56];  } pthread_mutex_t;
typedef struct _opaque_pthread_mutexattr_t { long __sig; char __opaque[8];   } pthread_mutexattr_t;
typedef struct _opaque_pthread_cond_t      { long __sig; char __opaque[40];  } pthread_cond_t;
typedef struct _opaque_pthread_condattr_t  { long __sig; char __opaque[8];   } pthread_condattr_t;
typedef struct _opaque_pthread_once_t      { long __sig; char __opaque[8];   } pthread_once_t;
typedef struct _opaque_pthread_rwlock_t    { long __sig; char __opaque[192]; } pthread_rwlock_t;
typedef struct _opaque_pthread_rwlockattr_t { long __sig; char __opaque[16]; } pthread_rwlockattr_t;
__BEGIN_DECLS
int pthread_create(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
int pthread_join(pthread_t, void **);
int pthread_detach(pthread_t);
int pthread_cancel(pthread_t);
pthread_t pthread_self(void);
int pthread_equal(pthread_t, pthread_t);
void pthread_exit(void *) __attribute__((noreturn));
int pthread_setname_np(const char *);
int pthread_getname_np(pthread_t, char *, size_t);
int pthread_attr_init(pthread_attr_t *);
int pthread_attr_destroy(pthread_attr_t *);
int pthread_attr_setdetachstate(pthread_attr_t *, int);
int pthread_attr_setstacksize(pthread_attr_t *, size_t);
int pthread_mutex_init(pthread_mutex_t *, const pthread_mutexattr_t *);
int pthread_mutex_destroy(pthread_mutex_t *);
int pthread_mutex_lock(pthread_mutex_t *);
int pthread_mutex_trylock(pthread_mutex_t *);
int pthread_mutex_unlock(pthread_mutex_t *);
int pthread_mutexattr_init(pthread_mutexattr_t *);
int pthread_mutexattr_destroy(pthread_mutexattr_t *);
int pthread_mutexattr_settype(pthread_mutexattr_t *, int);
int pthread_cond_init(pthread_cond_t *, const pthread_condattr_t *);
int pthread_cond_destroy(pthread_cond_t *);
int pthread_cond_wait(pthread_cond_t *, pthread_mutex_t *);
int pthread_cond_timedwait(pthread_cond_t *, pthread_mutex_t *, const struct timespec *);
int pthread_cond_signal(pthread_cond_t *);
int pthread_cond_broadcast(pthread_cond_t *);
int pthread_once(pthread_once_t *, void (*)(void));
int pthread_key_create(pthread_key_t *, void (*)(void *));
int pthread_key_delete(pthread_key_t);
void *pthread_getspecific(pthread_key_t);
int pthread_setspecific(pthread_key_t, const void *);
int pthread_rwlock_init(pthread_rwlock_t *, const pthread_rwlockattr_t *);
int pthread_rwlock_destroy(pthread_rwlock_t *);
int pthread_rwlock_rdlock(pthread_rwlock_t *);
int pthread_rwlock_wrlock(pthread_rwlock_t *);
int pthread_rwlock_unlock(pthread_rwlock_t *);
__END_DECLS
#define PTHREAD_MUTEX_INITIALIZER   { 0x32AAABA7L, { 0 } }
#define PTHREAD_COND_INITIALIZER    { 0x3CB0B1BBL, { 0 } }
#define PTHREAD_ONCE_INIT           { 0x30B1BCBAL, { 0 } }
#define PTHREAD_RWLOCK_INITIALIZER  { 0x2DA6E4A7L, { 0 } }
#define PTHREAD_MUTEX_NORMAL     0
#define PTHREAD_MUTEX_ERRORCHECK 1
#define PTHREAD_MUTEX_RECURSIVE  2
#define PTHREAD_MUTEX_DEFAULT    PTHREAD_MUTEX_NORMAL
#define PTHREAD_CREATE_JOINABLE 1
#define PTHREAD_CREATE_DETACHED 2
#define PTHREAD_CANCELED ((void *)-1)
#endif
'''

HEADERS['sched.h'] = r'''#ifndef _SCHED_H_
#define _SCHED_H_
#include <sys/cdefs.h>
__BEGIN_DECLS
int sched_yield(void);
int sched_get_priority_max(int);
int sched_get_priority_min(int);
__END_DECLS
#endif
'''

HEADERS['sys/stat.h'] = r'''#ifndef _SYS_STAT_H_
#define _SYS_STAT_H_
#include <sys/cdefs.h>
#include <sys/types.h>
#include <stdint.h>
#include <time.h>
struct stat {
    dev_t            st_dev;
    mode_t           st_mode;
    nlink_t          st_nlink;
    ino_t            st_ino;
    uid_t            st_uid;
    gid_t            st_gid;
    dev_t            st_rdev;
    struct timespec  st_atimespec;
    struct timespec  st_mtimespec;
    struct timespec  st_ctimespec;
    struct timespec  st_birthtimespec;
    off_t            st_size;
    blkcnt_t         st_blocks;
    blksize_t        st_blksize;
    uint32_t         st_flags;
    uint32_t         st_gen;
    int32_t          st_lspare;
    int64_t          st_qspare[2];
};
__BEGIN_DECLS
int stat(const char *, struct stat *);
int fstat(int, struct stat *);
int lstat(const char *, struct stat *);
int chmod(const char *, mode_t);
int fchmod(int, mode_t);
int mkdir(const char *, mode_t);
int mkfifo(const char *, mode_t);
mode_t umask(mode_t);
__END_DECLS
#define S_IFMT   0170000
#define S_IFIFO  0010000
#define S_IFCHR  0020000
#define S_IFDIR  0040000
#define S_IFBLK  0060000
#define S_IFREG  0100000
#define S_IFLNK  0120000
#define S_IFSOCK 0140000
#define S_ISUID 0004000
#define S_ISGID 0002000
#define S_ISVTX 0001000
#define S_IRWXU 0000700
#define S_IRUSR 0000400
#define S_IWUSR 0000200
#define S_IXUSR 0000100
#define S_IRWXG 0000070
#define S_IRGRP 0000040
#define S_IWGRP 0000020
#define S_IXGRP 0000010
#define S_IRWXO 0000007
#define S_IROTH 0000004
#define S_IWOTH 0000002
#define S_IXOTH 0000001
#define S_ISDIR(m)  (((m) & S_IFMT) == S_IFDIR)
#define S_ISREG(m)  (((m) & S_IFMT) == S_IFREG)
#define S_ISLNK(m)  (((m) & S_IFMT) == S_IFLNK)
#define S_ISCHR(m)  (((m) & S_IFMT) == S_IFCHR)
#define S_ISBLK(m)  (((m) & S_IFMT) == S_IFBLK)
#define S_ISFIFO(m) (((m) & S_IFMT) == S_IFIFO)
#define S_ISSOCK(m) (((m) & S_IFMT) == S_IFSOCK)
#endif
'''

HEADERS['sys/mman.h'] = r'''#ifndef _SYS_MMAN_H_
#define _SYS_MMAN_H_
#include <sys/cdefs.h>
#include <sys/types.h>
__BEGIN_DECLS
void *mmap(void *, size_t, int, int, int, off_t);
int   munmap(void *, size_t);
int   mprotect(void *, size_t, int);
int   msync(void *, size_t, int);
int   madvise(void *, size_t, int);
int   mlock(const void *, size_t);
int   munlock(const void *, size_t);
__END_DECLS
#define PROT_NONE  0x0
#define PROT_READ  0x1
#define PROT_WRITE 0x2
#define PROT_EXEC  0x4
#define MAP_SHARED    0x0001
#define MAP_PRIVATE   0x0002
#define MAP_FIXED     0x0010
#define MAP_ANON      0x1000
#define MAP_ANONYMOUS 0x1000
#define MAP_NORESERVE 0x0040
#define MAP_FAILED ((void *)-1)
#define MS_ASYNC      0x0001
#define MS_INVALIDATE 0x0002
#define MS_SYNC       0x0010
#define MADV_NORMAL     0
#define MADV_RANDOM     1
#define MADV_SEQUENTIAL 2
#define MADV_WILLNEED   3
#define MADV_DONTNEED   4
#define MADV_FREE       5
#endif
'''

HEADERS['xlocale.h'] = r'''/* Darwin keeps its locale objects behind <xlocale.h>; libc++'s locale support includes it
   directly under __APPLE__, so the declarations have to be here rather than in <locale.h>. */
#ifndef _XLOCALE_H_
#define _XLOCALE_H_
#include <sys/cdefs.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdio.h>
#include <wchar.h>
struct _xlocale;
typedef struct _xlocale *locale_t;
struct lconv {
    char *decimal_point; char *thousands_sep; char *grouping;
    char *int_curr_symbol; char *currency_symbol; char *mon_decimal_point;
    char *mon_thousands_sep; char *mon_grouping; char *positive_sign; char *negative_sign;
    char int_frac_digits; char frac_digits; char p_cs_precedes; char p_sep_by_space;
    char n_cs_precedes; char n_sep_by_space; char p_sign_posn; char n_sign_posn;
    char int_p_cs_precedes; char int_p_sep_by_space; char int_n_cs_precedes;
    char int_n_sep_by_space; char int_p_sign_posn; char int_n_sign_posn;
};
__BEGIN_DECLS
locale_t newlocale(int, const char *, locale_t);
locale_t duplocale(locale_t);
void     freelocale(locale_t);
locale_t uselocale(locale_t);
struct lconv *localeconv(void);
struct lconv *localeconv_l(locale_t);
char *setlocale(int, const char *);
double strtod_l(const char *, char **, locale_t);
float  strtof_l(const char *, char **, locale_t);
long   strtol_l(const char *, char **, int, locale_t);
unsigned long strtoul_l(const char *, char **, int, locale_t);
long long strtoll_l(const char *, char **, int, locale_t);
unsigned long long strtoull_l(const char *, char **, int, locale_t);
int    strcoll_l(const char *, const char *, locale_t);
size_t strxfrm_l(char *, const char *, size_t, locale_t);
int    isalnum_l(int, locale_t);
int    isalpha_l(int, locale_t);
int    isblank_l(int, locale_t);
int    iscntrl_l(int, locale_t);
int    isdigit_l(int, locale_t);
int    isgraph_l(int, locale_t);
int    islower_l(int, locale_t);
int    isprint_l(int, locale_t);
int    ispunct_l(int, locale_t);
int    isspace_l(int, locale_t);
int    isupper_l(int, locale_t);
int    isxdigit_l(int, locale_t);
int    tolower_l(int, locale_t);
int    toupper_l(int, locale_t);
size_t mbrtowc_l(wchar_t *, const char *, size_t, mbstate_t *, locale_t);
int    mbsinit_l(const mbstate_t *, locale_t);
long double strtold_l(const char *, char **, locale_t);
int    sscanf_l(const char *, locale_t, const char *, ...);
int    snprintf_l(char *, size_t, locale_t, const char *, ...);
int    asprintf_l(char **, locale_t, const char *, ...);
int    vsnprintf_l(char *, size_t, locale_t, const char *, va_list);
int    sprintf_l(char *, locale_t, const char *, ...);
int    fprintf_l(FILE *, locale_t, const char *, ...);
__END_DECLS
#define LC_COLLATE_MASK  (1 << 0)
#define LC_CTYPE_MASK    (1 << 1)
#define LC_MESSAGES_MASK (1 << 2)
#define LC_MONETARY_MASK (1 << 3)
#define LC_NUMERIC_MASK  (1 << 4)
#define LC_TIME_MASK     (1 << 5)
#define LC_ALL_MASK      (LC_COLLATE_MASK | LC_CTYPE_MASK | LC_MESSAGES_MASK | \
                          LC_MONETARY_MASK | LC_NUMERIC_MASK | LC_TIME_MASK)
#endif
'''

HEADERS['locale.h'] = r'''#ifndef _LOCALE_H_
#define _LOCALE_H_
#include <sys/cdefs.h>
#include <xlocale.h>
#define LC_ALL      0
#define LC_COLLATE  1
#define LC_CTYPE    2
#define LC_MONETARY 3
#define LC_NUMERIC  4
#define LC_TIME     5
#define LC_MESSAGES 6
#endif
'''

HEADERS['nl_types.h'] = r'''#ifndef _NL_TYPES_H_
#define _NL_TYPES_H_
#include <sys/cdefs.h>
typedef void *nl_catd;
#define NL_SETD       1
#define NL_CAT_LOCALE 1
__BEGIN_DECLS
nl_catd catopen(const char *, int);
int     catclose(nl_catd);
char   *catgets(nl_catd, int, int, const char *);
__END_DECLS
#endif
'''

HEADERS['TargetConditionals.h'] = r'''#ifndef __TARGETCONDITIONALS__
#define __TARGETCONDITIONALS__
#define TARGET_OS_MAC        0
#define TARGET_OS_OSX        0
#define TARGET_OS_IPHONE     1
#define TARGET_OS_IOS        1
#define TARGET_OS_TV         0
#define TARGET_OS_WATCH      0
#define TARGET_OS_VISION     0
#define TARGET_OS_SIMULATOR  0
#define TARGET_OS_EMBEDDED   1
#define TARGET_OS_UIKITFORMAC 0
#define TARGET_OS_MACCATALYST 0
#define TARGET_OS_DRIVERKIT  0
#define TARGET_CPU_PPC       0
#define TARGET_CPU_PPC64     0
#define TARGET_CPU_68K       0
#define TARGET_CPU_X86       0
#define TARGET_CPU_X86_64    0
#define TARGET_CPU_ARM       0
#define TARGET_CPU_ARM64     1
#define TARGET_RT_LITTLE_ENDIAN 1
#define TARGET_RT_BIG_ENDIAN    0
#define TARGET_RT_64_BIT        1
#endif
'''

HEADERS['Availability.h'] = r'''#ifndef __AVAILABILITY__
#define __AVAILABILITY__
#define __OSX_AVAILABLE_STARTING(_osx, _ios)
#define __OSX_AVAILABLE_BUT_DEPRECATED(_a, _b, _c, _d)
#define __IOS_AVAILABLE(...)
#define __OSX_AVAILABLE(...)
#define API_AVAILABLE(...)
#define API_DEPRECATED(...)
#define API_UNAVAILABLE(...)
#endif
'''

HEADERS['objc/objc.h'] = r'''#ifndef _OBJC_OBJC_H_
#define _OBJC_OBJC_H_
#include <sys/cdefs.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
struct objc_class;
struct objc_object;
struct objc_selector;
typedef struct objc_class   *Class;
typedef struct objc_object  *id;
typedef struct objc_selector *SEL;
typedef id (*IMP)(id, SEL, ...);
#if __OBJC_BOOL_IS_BOOL
typedef bool BOOL;
#else
typedef signed char BOOL;
#endif
#ifndef nil
#  define nil ((id)0)
#endif
#ifndef Nil
#  define Nil ((Class)0)
#endif
#endif
'''

HEADERS['objc/runtime.h'] = r'''#ifndef _OBJC_RUNTIME_H_
#define _OBJC_RUNTIME_H_
#include <objc/objc.h>
#include <stddef.h>
#include <stdint.h>
typedef struct objc_method *Method;
typedef struct objc_ivar *Ivar;
typedef struct objc_property *objc_property_t;
typedef struct objc_method_description { SEL name; char *types; } objc_method_description;
__BEGIN_DECLS
const char *class_getName(Class);
Class       object_getClass(id);
Class       objc_getClass(const char *);
Class       objc_lookUpClass(const char *);
const char *object_getClassName(id);
SEL         sel_registerName(const char *);
const char *sel_getName(SEL);
BOOL        class_addMethod(Class, SEL, IMP, const char *);
Method     *class_copyMethodList(Class, unsigned *);
const char *method_getTypeEncoding(Method);
SEL         method_getName(Method);
void        method_exchangeImplementations(Method, Method);
Class       class_getSuperclass(Class);
BOOL        class_isMetaClass(Class);
size_t      class_getInstanceSize(Class);
Ivar       *class_copyIvarList(Class, unsigned *);
const char *ivar_getName(Ivar);
const char *ivar_getTypeEncoding(Ivar);
ptrdiff_t   ivar_getOffset(Ivar);
id          objc_getAssociatedObject(id, const void *);
void        objc_setAssociatedObject(id, const void *, id, uintptr_t);
__END_DECLS
#endif
'''

HEADERS['objc/message.h'] = r'''#ifndef _OBJC_MESSAGE_H_
#define _OBJC_MESSAGE_H_
#include <objc/objc.h>
__BEGIN_DECLS
id objc_msgSend(id, SEL, ...);
id objc_msgSendSuper(void *, SEL, ...);
long double objc_msgSend_fpret(id, SEL, ...);
void objc_msgSend_stret(void *, id, SEL, ...);
void objc_msgSendSuper_stret(void *, void *, SEL, ...);
__END_DECLS
#endif
'''

HEADERS['dispatch/dispatch.h'] = r'''/* Dispatch as C++ sees it: plain pointers, not Objective-C objects (the guest compiles a C++
   translation unit with OS_OBJECT_USE_OBJC=0, and this client only passes queues to
   dispatch_async_f). */
#ifndef _DISPATCH_H_
#define _DISPATCH_H_
#include <sys/cdefs.h>
#include <stddef.h>
#include <stdint.h>
struct dispatch_queue_s;
struct dispatch_group_s;
struct dispatch_semaphore_s;
struct dispatch_source_s;
typedef struct dispatch_queue_s *dispatch_queue_t;
typedef struct dispatch_group_s *dispatch_group_t;
typedef struct dispatch_semaphore_s *dispatch_semaphore_t;
typedef struct dispatch_source_s *dispatch_source_t;
typedef void (*dispatch_function_t)(void *);
typedef long dispatch_once_t;
typedef uint64_t dispatch_time_t;
__BEGIN_DECLS
dispatch_queue_t dispatch_queue_create(const char *, void *);
void dispatch_async_f(dispatch_queue_t, void *, dispatch_function_t);
void dispatch_sync_f(dispatch_queue_t, void *, dispatch_function_t);
void dispatch_barrier_async_f(dispatch_queue_t, void *, dispatch_function_t);
void dispatch_after_f(dispatch_time_t, dispatch_queue_t, void *, dispatch_function_t);
dispatch_queue_t dispatch_get_main_queue(void);
dispatch_queue_t dispatch_get_global_queue(long, unsigned long);
void dispatch_retain(dispatch_queue_t);
void dispatch_release(dispatch_queue_t);
dispatch_time_t dispatch_time(dispatch_time_t, int64_t);
dispatch_group_t dispatch_group_create(void);
long dispatch_group_wait(dispatch_group_t, dispatch_time_t);
void dispatch_group_leave(dispatch_group_t);
void dispatch_group_enter(dispatch_group_t);
void dispatch_group_notify_f(dispatch_group_t, dispatch_queue_t, void *, dispatch_function_t);
void dispatch_group_async_f(dispatch_group_t, dispatch_queue_t, void *, dispatch_function_t);
__END_DECLS
#define DISPATCH_QUEUE_SERIAL ((void *)0)
#define DISPATCH_TIME_NOW 0ull
#define DISPATCH_TIME_FOREVER (~0ull)
#define DISPATCH_ONCE_INIT 0l
#endif
'''

LAYOUT_CHECK = r'''/* Pins the sizes libSystem and the guest kernel will write through. A wrong number here is silent
   corruption at run time; this file turns it into a build failure instead. */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <dlfcn.h>
#include <wchar.h>
#include <ctype.h>
#include <errno.h>
#include <signal.h>
#include <sched.h>
#include <math.h>
#include <locale.h>
#include <xlocale.h>
#include <TargetConditionals.h>
#include <objc/objc.h>
#include <objc/runtime.h>
#include <objc/message.h>
#include <dispatch/dispatch.h>
_Static_assert(sizeof(void *) == 8, "arm64");
_Static_assert(sizeof(pthread_mutex_t) == 64, "Darwin pthread_mutex_t is 64 bytes");
_Static_assert(sizeof(pthread_cond_t) == 48, "Darwin pthread_cond_t is 48 bytes");
_Static_assert(sizeof(pthread_once_t) == 16, "Darwin pthread_once_t is 16 bytes");
_Static_assert(sizeof(pthread_attr_t) == 64, "Darwin pthread_attr_t is 64 bytes");
_Static_assert(sizeof(pthread_mutexattr_t) == 16, "Darwin pthread_mutexattr_t is 16 bytes");
_Static_assert(sizeof(pthread_condattr_t) == 16, "Darwin pthread_condattr_t is 16 bytes");
_Static_assert(sizeof(pthread_rwlock_t) == 200, "Darwin pthread_rwlock_t is 200 bytes");
_Static_assert(sizeof(struct stat) == 144, "Darwin struct stat is 144 bytes");
_Static_assert(sizeof(struct timespec) == 16, "timespec");
_Static_assert(sizeof(struct timeval) == 16, "timeval");
_Static_assert(sizeof(struct tm) == 56, "Darwin struct tm is 56 bytes");
_Static_assert(sizeof(BOOL) == 1, "arm64 BOOL is bool");
_Static_assert(sizeof(SEL) == 8, "SEL");
_Static_assert(sizeof(pthread_key_t) == 8, "Darwin pthread_key_t is unsigned long");
__attribute__((unused)) static int layout_ok(void) {
    struct stat st;
    struct timespec ts;
    pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER;
    return (int)(st.st_size + ts.tv_nsec + m.__sig);
}
'''

CFLAGS_COMMON = ['-target', 'arm64-apple-ios17.0', '-std=c++17',
                 '-nostdinc++', '-fno-exceptions', '-fno-rtti',
                 '-D_LIBCPP_HAS_NO_EXCEPTIONS', '-D_LIBCPP_HAS_NO_RTTI']


def include_flags(root):
    # -isysroot puts <root>/usr/include where the platform headers live and leaves clang's own
    # resource directory last, which is where it belongs (stdarg.h, stdbool.h, float.h only).
    # libc++ has to be found before any of them: its <stddef.h> and <stdint.h> are wrappers that
    # include_next into the platform's, and it refuses to work if it is handed clang's instead.
    return ['-isysroot', str(root), '-isystem', str(LIBCXX)]


def write_headers(root):
    include = root / 'usr/include'
    (root / 'usr/lib').mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in HEADERS.items():
        path = include / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        written.append(name)
    (root / 'check_layout.cpp').write_text(LAYOUT_CHECK)
    return written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, default=DEFAULT_ROOT)
    ap.add_argument('--check', action='store_true', help='compile the layout checks')
    ap.add_argument('--compile', nargs='*', default=[], help='extra sources to syntax-check')
    ap.add_argument('--include', nargs='*', default=[], help='extra -I directories for those sources')
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args()

    written = write_headers(args.root)
    if not args.quiet:
        print('wrote %d headers under %s' % (len(written), args.root / 'usr/include'))
        for name in sorted(written):
            print('  %s' % name)
    if not args.check and not args.compile:
        return 0

    sources = ([args.root / 'check_layout.cpp'] if args.check else []) + \
              [Path(p) for p in args.compile]
    extra = [flag for d in args.include for flag in ('-I', d)]
    failures = 0
    for source in sources:
        argv = ['clang++', *CFLAGS_COMMON, *include_flags(args.root), *extra, '-fsyntax-only',
                '-ferror-limit=0', str(source)]
        result = subprocess.run(argv, capture_output=True, text=True)
        status = 'OK' if result.returncode == 0 else 'FAILED'
        print('\n== %s: %s ==' % (source.name, status))
        if result.returncode != 0:
            failures += 1
            lines = [l for l in result.stderr.splitlines() if 'error' in l]
            for line in lines[:40]:
                print('  ' + line)
            print('  (%d error lines)' % len(lines))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
