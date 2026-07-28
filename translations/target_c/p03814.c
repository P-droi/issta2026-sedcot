#include <stdio.h>
#include <string.h>

int main(){
    char s[200001], * a, * z;
    scanf("%s", s);
    a = strchr(s, 'A');
    z = strrchr(s, 'Z');
    printf("%ld\n", (z-s+1) - (a-s));
    return 0;
}