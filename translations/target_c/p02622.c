#define _CRT_SECURE_NO_WARNINGS
#include<stdio.h>

int main(){
    int i;
    int c = 0;
    char s[200001], t[200001];

    scanf("%s", s);
    scanf("%s", t);

    for(i = 0;s[i] != '\0';i++) if(s[i] != t[i]) c++;
    printf("%d", c);

    return 0;
}