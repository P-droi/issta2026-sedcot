#include <stdio.h>

int main(void)
{
    char a;
    a=getchar();
    if(a=='a'||a=='e'||a=='i'||a=='o'||a=='u') printf("vowel");
    else printf("consonant");
    return 0;
}
